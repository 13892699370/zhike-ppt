import asyncio
import json
import logging
import os
import re
import shutil
import sqlite3
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError

from . import config, db, jobs
from .generator import PipelineError, run_pipeline
from .lecture import generate_lecture
from .llm import LLMError
from .perf import summarize
from .ppt_builder import build_deck
from .qc_models import (
    RULE_VERSION, QCCheckRequest, QCIssue, QCReportDetail, QCReportSummary,
)
from .qc_rules import (
    deck_content_from_row, deck_fingerprint, run_rule_check, sort_issues,
)
from .schemas import (
    DeckContent, DeckResponse, DeckSummary, GenerateRequest, LectureRequest,
    LectureResponse, RenameRequest, TTSRequest,
)
from .tts import TTSError, synthesize

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="智课 PPT API", version="2.0.0", lifespan=lifespan)
logger = logging.getLogger("zhike")

MAX_CONCURRENT_GENERATE = int(os.getenv("MAX_CONCURRENT_GENERATE", "2"))
_generating = 0
_generate_lock = asyncio.Lock()

# 当前请求对应的生成任务：让 _generate_impl 保持单参数签名（现有测试会替换它）
_current_job: ContextVar[Optional[jobs.Job]] = ContextVar("zhike_current_job", default=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Task-Id"],
)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    logger.exception("unhandled error on %s", request.url.path)
    headers = {}
    job = _current_job.get()
    if job is not None:
        headers["X-Task-Id"] = job.task_id
    return JSONResponse(
        status_code=500,
        content={"detail": {"code": "server_error", "message": "服务内部错误，请稍后重试。"}},
        headers=headers,
    )


def _deck_dir(deck_id: str) -> Path:
    if not deck_id.isalnum():
        raise HTTPException(404, detail={"code": "not_found", "message": "课件不存在。"})
    return config.DATA_DIR / deck_id


def _get_deck_row(deck_id: str) -> dict:
    row = db.get_deck(deck_id)
    if not row:
        raise HTTPException(404, detail={"code": "not_found", "message": "课件不存在或已被删除。"})
    return row


def _load_deck(deck_id: str) -> DeckResponse:
    row = _get_deck_row(deck_id)
    return DeckResponse(
        id=row["id"], title=row["title"], subtitle=row["subtitle"],
        audience=row["audience"], prompt=row["prompt"], slides=row["slides"],
        created_at=row["created_at"],
    )


@app.get("/api/health")
async def health():
    return {"status": "ok", "ai_configured": config.ai_configured()}


@app.get("/api/decks")
async def list_decks():
    return {"decks": await asyncio.to_thread(db.list_decks)}


TASK_ID_PATTERN = re.compile(r"^[a-zA-Z0-9]{1,32}$")


async def _requested_task_id(req: GenerateRequest) -> Optional[str]:
    """客户端自带任务编号时必须唯一，否则两个任务会共用同一份状态与取消标记。"""
    requested = (req.task_id or "").strip()
    if not requested:
        return None
    if not TASK_ID_PATTERN.match(requested):
        raise HTTPException(400, detail={"code": "invalid_input", "message": "任务编号格式不正确。"})
    if jobs.get(requested) is not None or await asyncio.to_thread(db.get_perf_run, requested):
        raise HTTPException(409, detail={"code": "duplicate_task", "message": "该任务编号已存在，请重新提交。"})
    return requested


@app.post("/api/generate", response_model=DeckResponse)
async def generate(req: GenerateRequest, response: Response):
    # 生成会消耗 AI 额度：限制并发，避免重复提交或多人同时点击把额度打满
    global _generating
    requested = await _requested_task_id(req)
    async with _generate_lock:
        if _generating >= MAX_CONCURRENT_GENERATE:
            raise HTTPException(
                429,
                detail={"code": "busy", "message": "当前生成任务较多，请稍后再试。"},
            )
        _generating += 1
    try:
        job = jobs.create(len(req.prompt), task_id=requested)
        response.headers["X-Task-Id"] = job.task_id
        token = _current_job.set(job)
        try:
            return await _generate_impl(req)
        finally:
            _current_job.reset(token)
    finally:
        async with _generate_lock:
            _generating -= 1


async def _generate_impl(req: GenerateRequest):
    job = _current_job.get() or jobs.create(len(req.prompt))
    try:
        resp, _ = await run_pipeline(req.prompt, job)
    except PipelineError as e:
        raise HTTPException(e.status, detail={"code": e.code, "message": e.message})
    return resp


@app.get("/api/jobs/{task_id}")
async def job_status(task_id: str):
    job = jobs.get(task_id)
    if job is not None:
        return job.snapshot()
    row = await asyncio.to_thread(db.get_perf_run, task_id)
    if not row:
        raise HTTPException(404, detail={"code": "not_found", "message": "任务不存在或已过期。"})
    return jobs.snapshot_from_run(row)


@app.post("/api/jobs/{task_id}/cancel")
async def cancel_job(task_id: str):
    job = jobs.get(task_id)
    if job is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "任务不存在或已结束。"})
    if job.status not in ("queued", "running"):
        return {"ok": False, "status": job.status}
    job.request_cancel()
    return {"ok": True, "status": job.status}


@app.get("/api/perf")
async def perf_stats(limit: int = 20):
    runs = await asyncio.to_thread(db.list_perf_runs, min(max(limit, 1), 200))
    return {"runs": runs, "summary": summarize(runs)}


@app.get("/api/decks/{deck_id}", response_model=DeckResponse)
async def get_deck(deck_id: str):
    return _load_deck(deck_id)


@app.patch("/api/decks/{deck_id}")
async def rename_deck(deck_id: str, req: RenameRequest):
    row = _get_deck_row(deck_id)
    deck_dir = _deck_dir(deck_id)
    pptx_path = deck_dir / "course.pptx"
    tmp_path = deck_dir / "course.tmp.pptx"

    # 先重建到临时文件，成功后再替换并落库，避免数据库已改名而下载文件仍是旧标题
    try:
        content = DeckContent.model_validate(
            {"title": req.title, "subtitle": row["subtitle"], "audience": row["audience"], "slides": row["slides"]}
        )
        await asyncio.to_thread(build_deck, content, tmp_path)
    except Exception as e:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(500, detail={"code": "pptx_error", "message": f"重命名后重建 PPTX 失败：{e}"})

    await asyncio.to_thread(db.rename_deck, deck_id, req.title)
    tmp_path.replace(pptx_path)
    meta_path = deck_dir / "deck.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["title"] = req.title
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    updated = await asyncio.to_thread(db.get_deck, deck_id)
    return {"id": deck_id, "title": req.title, "updated_at": updated["updated_at"]}


@app.delete("/api/decks/{deck_id}")
async def delete_deck(deck_id: str):
    _get_deck_row(deck_id)
    await asyncio.to_thread(db.delete_deck, deck_id)
    deck_dir = _deck_dir(deck_id)
    if deck_dir.exists():
        await asyncio.to_thread(shutil.rmtree, deck_dir, True)
    return {"ok": True}


@app.get("/api/decks/{deck_id}/download")
async def download(deck_id: str):
    deck = _load_deck(deck_id)
    path = _deck_dir(deck_id) / "course.pptx"
    if not path.exists():
        raise HTTPException(404, detail={"code": "not_found", "message": "PPTX 文件不存在。"})
    safe_title = "".join(c for c in deck.title if c not in '\\/:*?"<>|').strip() or "智课PPT课件"
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=f"{safe_title}.pptx",
    )


@app.post("/api/decks/{deck_id}/qc", response_model=QCReportSummary)
async def create_qc_report(deck_id: str, req: QCCheckRequest):
    """只读规则质检：只读 decks / lectures，只写 qc_reports / qc_issues。

    不调用 LLM、不重建 PPTX、不修改课件，也不写 perf_runs。
    """
    if req.mode != "rule_only":
        raise HTTPException(
            400,
            detail={"code": "unsupported_mode", "message": "当前只支持 rule_only 规则检查模式。"},
        )
    row = _get_deck_row(deck_id)
    if not row["slides"]:
        raise HTTPException(422, detail={"code": "invalid_deck_data", "message": "课件没有页面数据，无法检查。"})
    try:
        deck = deck_content_from_row(row)
    except ValidationError:
        raise HTTPException(422, detail={"code": "invalid_deck_data", "message": "课件数据无法通过校验，无法检查。"})

    report_id = f"qc_{uuid4().hex[:16]}"
    started = time.perf_counter()
    # 已知业务异常：课件数据本身不合法，由调用方修正后重试，返回 422 并说明原因
    # 已知基础设施异常：讲解缓存读取失败，返回 500，但不暴露 SQL 与内部路径
    # 未知内部异常：只记录完整堆栈，客户端只得到通用提示
    # 质检链路不调用 LLM、不读取任何密钥配置，堆栈中不会出现 API Key 或 Secrets
    try:
        lecture_rows = await asyncio.to_thread(db.list_lectures, deck_id)
    except sqlite3.Error:
        logger.exception("qc lecture read failed for deck %s", deck_id)
        raise HTTPException(
            500, detail={"code": "qc_lecture_read_failed", "message": "讲解数据读取失败，请稍后重试。"}
        )
    try:
        issues, summary, coverage = await asyncio.to_thread(
            run_rule_check, deck, lecture_rows, report_id, deck_id
        )
    except Exception:
        logger.exception("qc check failed for deck %s", deck_id)
        raise HTTPException(
            500, detail={"code": "qc_check_failed", "message": "质检执行失败，请稍后重试。"}
        )
    duration_ms = round((time.perf_counter() - started) * 1000, 3)

    report = {
        "report_id": report_id,
        "deck_id": deck_id,
        "deck_fingerprint": deck_fingerprint(row),
        "mode": req.mode,
        "status": "completed",
        "rule_version": RULE_VERSION,
        "issue_count": len(issues),
        "duration_ms": duration_ms,
        "created_at": db.now_iso(),
        "coverage": coverage,
        "summary": summary,
    }
    try:
        await asyncio.to_thread(db.save_qc_report, report, [i.model_dump() for i in issues])
    except Exception:
        logger.exception("qc report save failed for deck %s", deck_id)
        raise HTTPException(500, detail={"code": "qc_save_failed", "message": "质检报告保存失败，课件未受影响。"})
    return report


@app.get("/api/qc/{report_id}", response_model=QCReportDetail)
async def get_qc_report(report_id: str):
    data = await asyncio.to_thread(db.get_qc_report, report_id)
    if not data:
        raise HTTPException(404, detail={"code": "not_found", "message": "质检报告不存在。"})
    data["issues"] = sort_issues([QCIssue.model_validate(i) for i in data["issues"]])
    return data


@app.post("/api/decks/{deck_id}/lecture", response_model=LectureResponse)
async def lecture(deck_id: str, req: LectureRequest):
    row = _get_deck_row(deck_id)
    slides = row["slides"]
    if req.slide_index >= len(slides):
        raise HTTPException(404, detail={"code": "not_found", "message": "页码超出范围。"})

    cached = await asyncio.to_thread(db.get_lecture, deck_id, req.slide_index)
    if cached:
        return LectureResponse(slide_index=req.slide_index, segments=cached)

    from .schemas import Slide
    slide = Slide.model_validate(slides[req.slide_index])
    prev_title = slides[req.slide_index - 1]["title"] if req.slide_index > 0 else ""
    next_title = slides[req.slide_index + 1]["title"] if req.slide_index + 1 < len(slides) else ""
    try:
        segments = await generate_lecture(row["title"], row["audience"], slide, prev_title, next_title)
    except LLMError as e:
        raise HTTPException(503, detail={"code": e.code, "message": e.message})
    await asyncio.to_thread(db.save_lecture, deck_id, req.slide_index, segments)
    return LectureResponse(slide_index=req.slide_index, segments=segments)


@app.post("/api/tts")
async def tts(req: TTSRequest):
    try:
        path = await synthesize(req.text)
    except TTSError as e:
        raise HTTPException(503, detail={"code": "tts_error", "message": e.message})
    return FileResponse(path, media_type="audio/wav")