"""性能统计模块与落库测试。"""

import json

import pytest

from app import db, perf


def run_dict(ok, total_ms, outline_ms, slides=11, calls=2, retries=0):
    stages = {name: {"status": "done", "ms": None} for name in perf.STAGE_NAMES}
    stages["outline"]["ms"] = outline_ms
    return {
        "ok": ok,
        "total_ms": total_ms,
        "stages": stages,
        "llm_call_count": calls,
        "retries": retries,
        "slides": slides,
    }


@pytest.fixture()
def temp_db(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "perf.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)
    db.init_db()


def test_recorder_captures_stage_timing_and_llm_metrics():
    rec = perf.PerfRecorder("model-x", "off", prompt_chars=12)
    rec.stage_start("outline")
    rec.record_llm_call(
        purpose="outline", model="model-x", thinking_mode="off", thinking_applied=True,
        ms=120.5, ok=True, retries=1, prompt_tokens=10, completion_tokens=20,
        reasoning_tokens=0, cached_prompt_tokens=5,
    )
    rec.stage_end("outline", slides=11)
    rec.stage_skip("topic_analysis", merged_into="outline")
    rec.finish(True, slides=11, deck_id="abc")

    data = rec.to_dict()
    assert data["ok"] is True
    assert data["slides"] == 11
    assert data["deck_id"] == "abc"
    assert data["llm_call_count"] == 1
    assert data["retries"] == 1
    assert data["stages"]["outline"]["status"] == "done"
    assert data["stages"]["outline"]["ms"] >= 0
    assert data["stages"]["topic_analysis"]["status"] == "skipped"
    assert data["stages"]["content"]["status"] == "aborted"
    assert data["llm_calls"][0]["reasoning_tokens"] == 0
    assert data["llm_calls"][0]["cached_prompt_tokens"] == 5


def test_stage_failure_is_recorded_with_error_code():
    rec = perf.PerfRecorder("m", "auto")
    rec.stage_start("content")
    rec.stage_fail("content", "llm_rate_limit", batches=3)
    rec.finish(False, error_code="llm_rate_limit")

    data = rec.to_dict()
    assert data["ok"] is False
    assert data["error_code"] == "llm_rate_limit"
    assert data["stages"]["content"]["status"] == "failed"
    assert data["stages"]["content"]["error_code"] == "llm_rate_limit"


def test_summarize_reports_avg_median_min_max_and_failure_rate():
    runs = [
        run_dict(True, 1000, 100),
        run_dict(True, 2000, 300),
        run_dict(True, 3000, 200),
        run_dict(False, 5000, None),
    ]
    summary = perf.summarize(runs)

    assert summary["runs"] == 4
    assert summary["succeeded"] == 3
    assert summary["failure_rate"] == 0.25
    assert summary["total_ms"] == {"avg": 2000.0, "median": 2000.0, "min": 1000.0, "max": 3000.0, "n": 3}
    assert summary["stages"]["outline"] == {"avg": 200.0, "median": 200.0, "min": 100.0, "max": 300.0, "n": 3}
    assert summary["avg_llm_calls"] == 2.0
    assert summary["avg_slides"] == 11.0


def test_summarize_handles_no_successful_runs():
    summary = perf.summarize([run_dict(False, None, None)])
    assert summary["succeeded"] == 0
    assert summary["failure_rate"] == 1.0
    assert summary["total_ms"]["n"] == 0
    assert summary["avg_llm_calls"] is None


def test_perf_run_roundtrips_through_sqlite(temp_db):
    rec = perf.PerfRecorder("model-x", "auto", prompt_chars=8)
    rec.stage_start("outline")
    rec.record_llm_call(
        purpose="outline", model="model-x", thinking_mode="auto", thinking_applied=False,
        ms=10.0, ok=True,
    )
    rec.stage_end("outline")
    rec.finish(True, slides=11, deck_id="d1")
    db.save_perf_run(rec.to_dict())

    row = db.get_perf_run(rec.task_id)
    assert row["task_id"] == rec.task_id
    assert row["ok"] is True
    assert row["slides"] == 11
    assert row["deck_id"] == "d1"
    assert row["stages"]["outline"]["status"] == "done"
    assert row["llm_calls"][0]["purpose"] == "outline"
    assert len(db.list_perf_runs(10)) == 1
    # 只记录度量，不记录提示词原文或密钥
    assert "教师输入" not in json.dumps(row, ensure_ascii=False)
    assert "api_key" not in json.dumps(row)


def test_failed_run_is_persisted_with_error_code(temp_db):
    rec = perf.PerfRecorder("m", "auto")
    rec.stage_start("outline")
    rec.stage_fail("outline", "llm_timeout")
    rec.finish(False, error_code="llm_timeout")
    db.save_perf_run(rec.to_dict())

    row = db.get_perf_run(rec.task_id)
    assert row["ok"] is False
    assert row["error_code"] == "llm_timeout"
    assert row["stages"]["outline"]["status"] == "failed"


def test_old_perf_runs_are_pruned(temp_db, monkeypatch):
    monkeypatch.setattr(db, "PERF_KEEP", 3)
    for _ in range(5):
        rec = perf.PerfRecorder("m", "auto")
        rec.finish(True, slides=6, deck_id="x")
        db.save_perf_run(rec.to_dict())

    rows = db.list_perf_runs(50)
    assert len(rows) == 3
