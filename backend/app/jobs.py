"""生成任务状态：真实阶段状态、取消标记与事件队列（为 SSE 预留）。

阶段状态只由后端实际执行到的位置写入，不使用定时器或按等待时间推算。
事件队列已经可用，但目前没有对外的 SSE 端点；接入 SSE 时只需在
subscribe() 拿到的队列上做流式转发，无需改动生成流程。
"""

import asyncio
import threading
import time
from typing import Any, Dict, List, Optional

from . import config
from .perf import STAGE_LABELS, STAGE_NAMES, PerfRecorder

MAX_JOBS = 200


class JobCancelled(Exception):
    """任务被取消。"""


class Job:
    """一次生成任务：性能记录 + 对外可见的真实状态。"""

    def __init__(self, prompt_chars: int = 0, task_id: Optional[str] = None):
        self.rec = PerfRecorder(
            model=config.LLM_MODEL,
            thinking_mode=config.thinking_mode("content"),
            prompt_chars=prompt_chars,
            task_id=task_id,
        )
        self.task_id = self.rec.task_id
        self.status = "queued"
        self.error_code: Optional[str] = None
        self.error_message: Optional[str] = None
        self._cancel_requested = False
        self._subscribers: List[asyncio.Queue] = []
        self._lock = threading.Lock()

    # ---- 事件（为 SSE 预留） ----
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=128)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _emit(self, event: Dict[str, Any]) -> None:
        event["task_id"] = self.task_id
        event["ts"] = round(time.time(), 3)
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                # 订阅方跟不上时丢弃事件，状态查询接口仍然返回真实状态
                pass

    # ---- 取消 ----
    @property
    def cancel_requested(self) -> bool:
        return self._cancel_requested

    def request_cancel(self) -> None:
        self._cancel_requested = True
        self._emit({"type": "cancel_requested"})

    def check_cancel(self) -> None:
        if self._cancel_requested:
            raise JobCancelled()

    # ---- 阶段（同时写入性能记录） ----
    def stage_start(self, name: str, **detail: Any) -> None:
        self.check_cancel()
        self.status = "running"
        self.rec.stage_start(name, **detail)
        self._emit({"type": "stage", "stage": name, "status": "running"})

    def stage_end(self, name: str, status: str = "done", **detail: Any) -> None:
        self.rec.stage_end(name, status, **detail)
        self._emit(
            {
                "type": "stage",
                "stage": name,
                "status": status,
                "ms": self.rec.stages[name]["ms"],
            }
        )

    def stage_skip(self, name: str, **detail: Any) -> None:
        self.rec.stage_skip(name, **detail)
        self._emit({"type": "stage", "stage": name, "status": "skipped"})

    def stage_fail(self, name: str, error_code: str, **detail: Any) -> None:
        self.rec.stage_fail(name, error_code, **detail)
        self._emit({"type": "stage", "stage": name, "status": "failed", "error_code": error_code})

    def record_llm_call(self, **kwargs: Any) -> None:
        self.rec.record_llm_call(**kwargs)
        self._emit(
            {
                "type": "llm_call",
                "purpose": kwargs.get("purpose"),
                "ms": round(float(kwargs.get("ms", 0.0)), 1),
                "ok": kwargs.get("ok"),
            }
        )

    # ---- 收尾 ----
    def succeed(self, *, slides: int, deck_id: str) -> None:
        self.status = "succeeded"
        self.rec.finish(True, slides=slides, deck_id=deck_id)
        self._emit({"type": "job", "status": "succeeded", "deck_id": deck_id, "slides": slides})

    def fail(self, error_code: str, message: str = "") -> None:
        self.status = "cancelled" if error_code == "cancelled" else "failed"
        self.error_code = error_code
        self.error_message = message
        self.rec.finish(False, error_code=error_code)
        self._emit({"type": "job", "status": self.status, "error_code": error_code})

    # ---- 对外状态 ----
    def snapshot(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "cancel_requested": self._cancel_requested,
            "deck_id": self.rec.deck_id,
            "slides": self.rec.slides,
            "model": self.rec.model,
            "thinking_mode": self.rec.thinking_mode,
            "content_mode": self.rec.content_mode,
            "total_ms": self.rec.total_ms,
            "llm_call_count": len(self.rec.llm_calls),
            "stages": [
                {
                    "name": name,
                    "label": STAGE_LABELS[name],
                    "status": self.rec.stages[name]["status"],
                    "ms": self.rec.stages[name]["ms"],
                    "error_code": self.rec.stages[name].get("error_code"),
                }
                for name in STAGE_NAMES
            ],
        }


_jobs: "Dict[str, Job]" = {}
_registry_lock = threading.Lock()


def create(prompt_chars: int = 0, task_id: Optional[str] = None) -> Job:
    job = Job(prompt_chars, task_id=task_id)
    with _registry_lock:
        _jobs[job.task_id] = job
        while len(_jobs) > MAX_JOBS:
            oldest = next(iter(_jobs))
            if _jobs[oldest].status in ("queued", "running"):
                break
            _jobs.pop(oldest, None)
    return job


def get(task_id: str) -> Optional[Job]:
    with _registry_lock:
        return _jobs.get(task_id)


def count_running() -> int:
    with _registry_lock:
        return sum(1 for j in _jobs.values() if j.status in ("queued", "running"))


def snapshot_from_run(run: Dict[str, Any]) -> Dict[str, Any]:
    """进程重启后从 perf_runs 还原任务状态，字段与 Job.snapshot() 保持一致。"""
    stages = run.get("stages") or {}
    code = run.get("error_code")
    if run.get("ok"):
        status = "succeeded"
    elif code == "cancelled":
        status = "cancelled"
    else:
        status = "failed"
    return {
        "task_id": run["task_id"],
        "status": status,
        "error_code": code,
        "error_message": None,
        "cancel_requested": False,
        "deck_id": run.get("deck_id"),
        "slides": run.get("slides", 0),
        "model": run.get("model", ""),
        "thinking_mode": run.get("thinking_mode", ""),
        "content_mode": run.get("content_mode"),
        "total_ms": run.get("total_ms"),
        "llm_call_count": run.get("llm_call_count", 0),
        "stages": [
            {
                "name": name,
                "label": STAGE_LABELS[name],
                "status": (stages.get(name) or {}).get("status", "pending"),
                "ms": (stages.get(name) or {}).get("ms"),
                "error_code": (stages.get(name) or {}).get("error_code"),
            }
            for name in STAGE_NAMES
        ],
    }
