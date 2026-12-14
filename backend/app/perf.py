"""生成性能统计：分阶段计时 + 每次 LLM 调用记录，落 SQLite 便于后续分析。

只记录耗时、token 用量、状态码等度量，不记录提示词原文、密钥或请求头。
"""

import time
import uuid
from typing import Any, Dict, List, Optional

# 阶段顺序即真实执行顺序；label 供后续 SSE 进度直接复用
STAGES: List[Dict[str, str]] = [
    {"name": "topic_analysis", "label": "分析课程主题"},
    {"name": "outline", "label": "规划教学大纲"},
    {"name": "content", "label": "生成教学内容"},
    {"name": "quality_check", "label": "检查教学质量"},
    {"name": "page_design", "label": "设计 PPT 页面"},
    {"name": "file_build", "label": "生成 PPT 文件"},
    {"name": "final_check", "label": "最终检查"},
]

STAGE_NAMES = [s["name"] for s in STAGES]
STAGE_LABELS = {s["name"]: s["label"] for s in STAGES}


class PerfRecorder:
    """一次生成任务的全部度量。计时用 perf_counter，墙钟用 time.time。"""

    def __init__(self, model: str, thinking_mode: str, prompt_chars: int = 0, task_id: Optional[str] = None):
        self.task_id = task_id or uuid.uuid4().hex[:12]
        self.model = model
        self.thinking_mode = thinking_mode
        self.prompt_chars = prompt_chars
        self.created_at = time.time()
        self._t0 = time.perf_counter()
        self.stages: Dict[str, Dict[str, Any]] = {
            name: {
                "status": "pending",
                "ms": None,
                "started_at": None,
                "ended_at": None,
                "error_code": None,
                "detail": {},
            }
            for name in STAGE_NAMES
        }
        self._stage_t0: Dict[str, float] = {}
        self.llm_calls: List[Dict[str, Any]] = []
        self.retries = 0
        self.ok: Optional[bool] = None
        self.error_code: Optional[str] = None
        self.slides = 0
        self.deck_id: Optional[str] = None
        self.content_mode: Optional[str] = None

    # ---- 阶段 ----
    def stage_start(self, name: str, **detail: Any) -> None:
        st = self.stages[name]
        st["status"] = "running"
        st["started_at"] = round(time.time(), 3)
        if detail:
            st["detail"].update(detail)
        self._stage_t0[name] = time.perf_counter()

    def stage_end(self, name: str, status: str = "done", **detail: Any) -> None:
        st = self.stages[name]
        t0 = self._stage_t0.get(name)
        st["ended_at"] = round(time.time(), 3)
        st["ms"] = round((time.perf_counter() - t0) * 1000, 1) if t0 is not None else None
        st["status"] = status
        if detail:
            st["detail"].update(detail)

    def stage_skip(self, name: str, **detail: Any) -> None:
        """阶段被跳过（例如没有触发修复）也要留痕，否则统计里会缺一段。"""
        self.stage_end(name, status="skipped", **detail)

    def stage_fail(self, name: str, error_code: str, **detail: Any) -> None:
        self.stage_end(name, status="failed", **detail)
        self.stages[name]["error_code"] = error_code

    # ---- LLM 调用 ----
    def record_llm_call(
        self,
        *,
        purpose: str,
        model: str,
        thinking_mode: str,
        thinking_applied: bool,
        ms: float,
        ok: bool,
        retries: int = 0,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        reasoning_tokens: Optional[int] = None,
        cached_prompt_tokens: Optional[int] = None,
        error_code: Optional[str] = None,
    ) -> None:
        self.retries += retries
        self.llm_calls.append(
            {
                "purpose": purpose,
                "model": model,
                "thinking_mode": thinking_mode,
                "thinking_applied": thinking_applied,
                "ms": round(ms, 1),
                "ok": ok,
                "retries": retries,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "reasoning_tokens": reasoning_tokens,
                "cached_prompt_tokens": cached_prompt_tokens,
                "error_code": error_code,
            }
        )

    # ---- 收尾 ----
    def finish(self, ok: bool, *, slides: int = 0, deck_id: Optional[str] = None,
               error_code: Optional[str] = None) -> None:
        self.ok = ok
        self.slides = slides
        self.deck_id = deck_id
        self.error_code = error_code
        for name, st in self.stages.items():
            if st["status"] in ("pending", "running"):
                st["status"] = "cancelled" if error_code == "cancelled" else "aborted"

    @property
    def total_ms(self) -> float:
        return round((time.perf_counter() - self._t0) * 1000, 1)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "created_at": round(self.created_at, 3),
            "model": self.model,
            "thinking_mode": self.thinking_mode,
            "prompt_chars": self.prompt_chars,
            "ok": self.ok,
            "error_code": self.error_code,
            "slides": self.slides,
            "deck_id": self.deck_id,
            "content_mode": self.content_mode,
            "total_ms": self.total_ms,
            "retries": self.retries,
            "llm_call_count": len(self.llm_calls),
            "stages": self.stages,
            "llm_calls": self.llm_calls,
        }


def summarize(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """把多次运行聚合成可对比的统计（平均/中位/最快/最慢/失败率）。"""

    def stats(values: List[float]) -> Dict[str, Optional[float]]:
        if not values:
            return {"avg": None, "median": None, "min": None, "max": None, "n": 0}
        ordered = sorted(values)
        mid = len(ordered) // 2
        median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
        return {
            "avg": round(sum(ordered) / len(ordered), 1),
            "median": round(median, 1),
            "min": round(ordered[0], 1),
            "max": round(ordered[-1], 1),
            "n": len(ordered),
        }

    ok_runs = [r for r in runs if r.get("ok")]
    total = [r["total_ms"] for r in ok_runs if r.get("total_ms")]
    stage_stats: Dict[str, Any] = {}
    for name in STAGE_NAMES:
        vals = [
            r["stages"][name]["ms"]
            for r in ok_runs
            if isinstance(r.get("stages", {}).get(name, {}).get("ms"), (int, float))
        ]
        stage_stats[name] = stats(vals)

    return {
        "runs": len(runs),
        "succeeded": len(ok_runs),
        "failure_rate": round(1 - len(ok_runs) / len(runs), 3) if runs else None,
        "total_ms": stats(total),
        "stages": stage_stats,
        "avg_llm_calls": round(sum(r.get("llm_call_count", 0) for r in ok_runs) / len(ok_runs), 2) if ok_runs else None,
        "avg_retries": round(sum(r.get("retries", 0) for r in ok_runs) / len(ok_runs), 2) if ok_runs else None,
        "avg_slides": round(sum(r.get("slides", 0) for r in ok_runs) / len(ok_runs), 1) if ok_runs else None,
    }
