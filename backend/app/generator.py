"""生成流水线：分阶段执行、计时埋点与可选的并行内容生成。

阶段顺序与 perf.STAGES 一致；每个阶段的状态只在该阶段真实开始/结束时写入，
不存在定时器或按等待时间推算的进度。
"""

import asyncio
import json
import logging
import shutil
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError

from . import config, db, jobs
from .jobs import Job, JobCancelled
from .llm import LLMError, chat_json
from .ppt_builder import build_deck
from .prompts import CONTENT_SYSTEM, OUTLINE_SYSTEM
from .qc import check_deck, merge_outline_titles, quality_control
from .schemas import DeckContent, DeckResponse, Outline, Slide

logger = logging.getLogger("zhike.generate")

# 分批生成时追加到 CONTENT_SYSTEM 之后：字段规则完全沿用，只改顶层结构与页数范围
BATCH_SUFFIX = """

【分批生成模式】本次只生成用户消息中列出的页面，输出顶层结构为 {"slides": [ ... ]}，
不要输出 title / subtitle / audience。slides 的数量、顺序、layout 必须与用户消息中列出的
大纲页面完全一致，其余字段规则与上文完全相同。"""


class PipelineError(Exception):
    def __init__(self, code: str, message: str, status: int = 500):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _split_batches(slides: List[Any], size: int) -> List[List[int]]:
    """按页数分批；练习页与其后的答案页必须同批，否则题数与答案数无法对应。"""
    batches: List[List[int]] = []
    i, n = 0, len(slides)
    while i < n:
        j = min(i + size, n)
        while (
            j < n
            and getattr(slides[j - 1], "layout", None) == "exercise"
            and getattr(slides[j], "layout", None) == "answer"
        ):
            j += 1
        batches.append(list(range(i, j)))
        i = j
    return batches


def _batch_user(prompt: str, outline: Outline, idxs: List[int]) -> str:
    subset = [outline.slides[i].model_dump() for i in idxs]
    return (
        f"教师原始输入：{prompt}\n\n"
        f"课程标题：{outline.title}；教学对象：{outline.audience}\n"
        f"本次只生成下列 {len(subset)} 页（顺序、layout 必须完全一致，不要生成其他页面）：\n"
        f"{json.dumps(subset, ensure_ascii=False)}\n"
        f"输出 JSON：{{\"slides\": [ ... ]}}，slides 长度必须为 {len(subset)}。"
    )


async def _gen_batch(prompt: str, outline: Outline, idxs: List[int], job: Job,
                     attempts: int) -> List[Slide]:
    """生成一批页面。失败只影响本批，不重跑已成功的批次。"""
    user = _batch_user(prompt, outline, idxs)
    last: Optional[BaseException] = None
    for attempt in range(max(1, attempts)):
        try:
            raw = await chat_json(
                CONTENT_SYSTEM + BATCH_SUFFIX, user, purpose="content", on_call=job.record_llm_call
            )
            slides_raw = raw.get("slides")
            if not isinstance(slides_raw, list) or len(slides_raw) != len(idxs):
                raise PipelineError(
                    "llm_bad_response",
                    f"第 {idxs[0] + 1}~{idxs[-1] + 1} 页返回的页数与大纲不一致，请重试。",
                    502,
                )
            return [Slide.model_validate(s) for s in slides_raw]
        except JobCancelled:
            raise
        except (LLMError, ValidationError, PipelineError) as e:
            last = e
            if attempt + 1 < max(1, attempts):
                await asyncio.sleep(1.0)
    if isinstance(last, LLMError):
        raise last
    if isinstance(last, PipelineError):
        raise last
    raise PipelineError("llm_bad_response", "AI 生成的课件内容格式不符合要求，请重试。", 502)


async def _content_single(prompt: str, outline: Outline, job: Job) -> DeckContent:
    content_user = (
        f"教师原始输入：{prompt}\n\n"
        f"已确认的课程大纲（slides 数量、顺序、layout 必须保持一致）：\n"
        f"{outline.model_dump_json()}"
    )
    raw = await chat_json(CONTENT_SYSTEM, content_user, purpose="content", on_call=job.record_llm_call)
    return DeckContent.model_validate(raw)


async def _content_batched(prompt: str, outline: Outline, job: Job, size: int) -> Tuple[DeckContent, Dict[str, Any]]:
    batches = _split_batches(outline.slides, size)
    sem = asyncio.Semaphore(max(1, config.GENERATE_MAX_PARALLEL))

    async def one(idxs: List[int]) -> List[Slide]:
        async with sem:
            job.check_cancel()
            return await _gen_batch(prompt, outline, idxs, job, attempts=2)

    # return_exceptions：某一批失败不打断其他批，成功结果按批次下标保存，页面顺序不依赖完成先后
    results = await asyncio.gather(*[one(b) for b in batches], return_exceptions=True)
    ok: Dict[int, List[Slide]] = {}
    failed: List[int] = []
    for i, r in enumerate(results):
        if isinstance(r, list):
            ok[i] = r
        elif isinstance(r, JobCancelled):
            raise r
        else:
            failed.append(i)
            logger.warning("batch %s failed in parallel mode: %r", i, r)

    serial_fallback = 0
    for i in failed:
        job.check_cancel()
        ok[i] = await _gen_batch(prompt, outline, batches[i], job, attempts=1)
        serial_fallback += 1

    slides = [s for i in range(len(batches)) for s in ok[i]]
    deck = DeckContent(
        title=outline.title,
        subtitle=outline.subtitle,
        audience=outline.audience,
        slides=slides,
    )
    return deck, {
        "batches": len(batches),
        "batch_size": size,
        "parallel": max(1, config.GENERATE_MAX_PARALLEL),
        "failed_batches": len(failed),
        "serial_fallback": serial_fallback,
    }


async def _generate_content(prompt: str, outline: Outline, job: Job) -> Tuple[DeckContent, Dict[str, Any]]:
    size = config.GENERATE_BATCH_SIZE
    if size > 0 and len(_split_batches(outline.slides, size)) > 1:
        job.rec.content_mode = f"batch:{size}x{config.GENERATE_MAX_PARALLEL}"
        deck, detail = await _content_batched(prompt, outline, job, size)
    else:
        job.rec.content_mode = "single"
        deck = await _content_single(prompt, outline, job)
        detail = {"batches": 1, "parallel": 1}
    return deck, detail


def _persist(job: Job) -> None:
    """性能记录落库失败不能影响生成结果本身。"""
    try:
        db.save_perf_run(job.rec.to_dict())
    except Exception:
        logger.exception("failed to persist perf run %s", job.task_id)


def _cleanup(job: Job) -> None:
    """任务没有成功时删掉已创建的课件目录，避免留下没有数据库记录的文件。"""
    deck_dir = getattr(job, "cleanup_dir", None)
    if deck_dir is not None:
        shutil.rmtree(deck_dir, ignore_errors=True)
        job.cleanup_dir = None


async def run_pipeline(prompt: str, job: Optional[Job] = None) -> Tuple[DeckResponse, Dict[str, Any]]:
    job = job or jobs.create(len(prompt))
    try:
        resp = await _run_stages(prompt, job)
    except JobCancelled as e:
        _cleanup(job)
        job.fail("cancelled", "生成已取消。")
        _persist(job)
        raise PipelineError("cancelled", "生成已取消。", 499) from e
    except PipelineError as e:
        _cleanup(job)
        job.fail(e.code, e.message)
        _persist(job)
        raise
    except LLMError as e:
        _cleanup(job)
        job.fail(e.code, e.message)
        _persist(job)
        raise PipelineError(e.code, e.message, 503) from e
    except Exception as e:
        _cleanup(job)
        job.fail("server_error", str(e)[:200])
        _persist(job)
        raise
    job.cleanup_dir = None
    job.succeed(slides=len(resp.slides), deck_id=resp.id)
    _persist(job)
    return resp, job.rec.to_dict()


async def _run_stages(prompt: str, job: Job) -> DeckResponse:
    if not config.ai_configured():
        raise PipelineError(
            "ai_not_configured",
            "AI 尚未配置：请在 backend/.env 中填写 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 后重启后端。",
            503,
        )

    # 主题分析当前与大纲规划由同一次 LLM 调用完成，单独计时只会得到一个虚假的阶段
    job.stage_skip(
        "topic_analysis",
        merged_into="outline",
        reason="主题分析与大纲规划由同一次 LLM 调用完成",
    )

    job.stage_start("outline", model=config.LLM_MODEL)
    try:
        outline_raw = await chat_json(
            OUTLINE_SYSTEM, f"教师输入：{prompt}", purpose="outline", on_call=job.record_llm_call
        )
        outline = Outline.model_validate(outline_raw)
    except LLMError as e:
        job.stage_fail("outline", e.code)
        raise PipelineError(e.code, e.message, 503) from e
    except ValidationError as e:
        logger.warning("outline validation failed: %s | raw=%s", e.errors()[:5], str(outline_raw)[:800])
        job.stage_fail("outline", "llm_bad_response")
        raise PipelineError("llm_bad_response", "AI 生成的大纲格式不符合要求，请重试。", 502) from e
    job.stage_end("outline", slides=len(outline.slides))

    job.stage_start("content")
    try:
        deck, detail = await _generate_content(prompt, outline, job)
    except LLMError as e:
        job.stage_fail("content", e.code)
        raise PipelineError(e.code, e.message, 503) from e
    except ValidationError as e:
        logger.warning("content validation failed: %s", e.errors()[:5])
        job.stage_fail("content", "llm_bad_response")
        raise PipelineError("llm_bad_response", "AI 生成的课件内容格式不符合要求，请重试。", 502) from e
    except PipelineError as e:
        job.stage_fail("content", e.code)
        raise

    if not deck.title:
        deck.title = outline.title
    if not deck.audience:
        deck.audience = outline.audience
    deck.slides[0].layout = "cover"
    deck = merge_outline_titles(deck, outline)
    job.stage_end("content", slides=len(deck.slides), mode=job.rec.content_mode, **detail)

    job.stage_start("quality_check")
    issues_before = len(check_deck(deck))
    deck = await quality_control(deck, on_call=job.record_llm_call)
    deck = merge_outline_titles(deck, outline)
    deck.slides[0].layout = "cover"
    issues_after = len(check_deck(deck))
    job.stage_end(
        "quality_check",
        issues_before=issues_before,
        issues_after=issues_after,
        repaired=issues_after < issues_before,
    )

    job.stage_start("page_design")
    deck_id = uuid.uuid4().hex[:12]
    created_at = datetime.now(timezone.utc).isoformat()
    slides_dump = json.loads(deck.model_dump_json())["slides"]
    resp = DeckResponse(
        id=deck_id, title=deck.title, subtitle=deck.subtitle, audience=deck.audience,
        prompt=prompt, slides=deck.slides, created_at=created_at,
    )
    job.stage_end("page_design", slides=len(slides_dump), layouts=len({s["layout"] for s in slides_dump}))

    job.stage_start("file_build")
    deck_dir = config.DATA_DIR / deck_id
    deck_dir.mkdir(parents=True, exist_ok=True)
    job.cleanup_dir = deck_dir
    pptx_path = deck_dir / "course.pptx"
    try:
        await asyncio.to_thread(build_deck, deck, pptx_path)
    except Exception as e:
        job.stage_fail("file_build", "pptx_error")
        raise PipelineError("pptx_error", f"PPTX 文件生成失败：{e}", 500) from e
    job.stage_end("file_build", bytes=pptx_path.stat().st_size)

    job.stage_start("final_check")
    try:
        await asyncio.to_thread(
            db.save_deck,
            deck_id, "guest", deck.title, deck.subtitle, deck.audience,
            prompt, slides_dump, created_at,
        )
        (deck_dir / "deck.json").write_text(resp.model_dump_json(), encoding="utf-8")
    except Exception as e:
        job.stage_fail("final_check", "db_error")
        raise PipelineError("server_error", f"课件保存失败：{e}", 500) from e
    if not pptx_path.exists() or pptx_path.stat().st_size == 0:
        job.stage_fail("final_check", "pptx_missing")
        raise PipelineError("pptx_error", "PPTX 文件生成后校验失败，请重试。", 500)
    job.stage_end("final_check", deck_id=deck_id)
    return resp
