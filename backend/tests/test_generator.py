"""生成流水线测试：阶段状态、并发分批、失败重试、取消与失败清理。"""

import asyncio

import pytest
from helpers import SLIDES, FakeLLM, outline_json

from app import config, db, generator, jobs, qc
from app.schemas import Outline


@pytest.fixture()
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 0)
    monkeypatch.setattr(config, "GENERATE_MAX_PARALLEL", 3)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)
    db.init_db()
    return tmp_path


@pytest.fixture()
def fake(monkeypatch):
    llm = FakeLLM()
    monkeypatch.setattr(generator, "chat_json", llm)
    monkeypatch.setattr(qc, "chat_json", llm)
    return llm


def run(prompt="Python print() 入门教学", job=None):
    return asyncio.run(generator.run_pipeline(prompt, job))


def test_pipeline_records_every_stage_in_order(env, fake):
    resp, perf = run()

    assert perf["ok"] is True
    assert perf["slides"] == len(SLIDES)
    assert perf["content_mode"] == "single"
    assert perf["llm_call_count"] == 2

    stages = perf["stages"]
    assert stages["topic_analysis"]["status"] == "skipped"
    order = ["outline", "content", "quality_check", "page_design", "file_build", "final_check"]
    for name in order:
        assert stages[name]["status"] == "done", name
        assert stages[name]["ms"] is not None, name
    starts = [stages[name]["started_at"] for name in order]
    assert starts == sorted(starts)
    assert perf["total_ms"] >= sum(stages[n]["ms"] for n in order)

    assert db.get_deck(resp.id) is not None
    assert (env / resp.id / "course.pptx").exists()


def test_batched_generation_keeps_outline_page_order(env, fake, monkeypatch):
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 4)

    resp, perf = run()

    assert [s.title for s in resp.slides] == [s["title"] for s in SLIDES]
    assert perf["content_mode"] == "batch:4x3"
    assert sum(1 for c in fake.calls if c["purpose"] == "content") == 3
    assert perf["stages"]["content"]["detail"]["batches"] == 3


def test_parallel_batches_are_bounded_by_max_parallel(env, monkeypatch):
    llm = FakeLLM(delay=0.15)
    monkeypatch.setattr(generator, "chat_json", llm)
    monkeypatch.setattr(qc, "chat_json", llm)
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 3)
    monkeypatch.setattr(config, "GENERATE_MAX_PARALLEL", 2)

    loop = asyncio.new_event_loop()
    started = loop.time()
    try:
        resp, perf = loop.run_until_complete(generator.run_pipeline("测试主题"))
    finally:
        loop.close()

    assert perf["ok"] is True
    assert [s.title for s in resp.slides] == [s["title"] for s in SLIDES]
    # 11 页 / 每批 3 页 = 4 批，并发上限 2 → 同时在跑的调用不超过 2
    assert llm.max_in_flight <= 2
    assert perf["stages"]["content"]["detail"]["batches"] == 4


def test_exercise_and_answer_stay_in_the_same_batch(env, fake, monkeypatch):
    """练习页与答案页被拆到两批时，题数与答案数无法对应，必须同批生成。"""
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 3)

    resp, perf = run()

    batches = generator._split_batches(Outline.model_validate(outline_json()).slides, 3)
    assert [len(b) for b in batches] == [3, 3, 4, 1]
    exercise_batch = next(b for b in batches if 8 in b)
    assert 9 in exercise_batch  # 答案页与练习页同批
    assert perf["stages"]["content"]["detail"]["batches"] == 4
    assert [s.title for s in resp.slides] == [s["title"] for s in SLIDES]


def test_failed_batch_is_retried_without_regenerating_others(env, monkeypatch):
    llm = FakeLLM(fail_times={"结果分析": 1})
    monkeypatch.setattr(generator, "chat_json", llm)
    monkeypatch.setattr(qc, "chat_json", llm)
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 4)

    resp, perf = run()

    assert perf["ok"] is True
    assert [s.title for s in resp.slides] == [s["title"] for s in SLIDES]
    assert llm.count("结果分析") == 2      # 失败的那一批重试一次
    assert llm.count("封面页") == 1        # 已成功的批次不重跑
    assert llm.count("课堂练习") == 1


def test_batch_failing_twice_falls_back_to_serial(env, monkeypatch):
    llm = FakeLLM(fail_times={"结果分析": 2})
    monkeypatch.setattr(generator, "chat_json", llm)
    monkeypatch.setattr(qc, "chat_json", llm)
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 4)

    resp, perf = run()

    assert perf["ok"] is True
    assert [s.title for s in resp.slides] == [s["title"] for s in SLIDES]
    assert llm.count("结果分析") == 3
    detail = perf["stages"]["content"]["detail"]
    assert detail["failed_batches"] == 1
    assert detail["serial_fallback"] == 1


def test_batch_failing_every_time_aborts_without_partial_deck(env, monkeypatch):
    llm = FakeLLM(fail_times={"结果分析": 99})
    monkeypatch.setattr(generator, "chat_json", llm)
    monkeypatch.setattr(qc, "chat_json", llm)
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 4)
    job = jobs.create(12)

    with pytest.raises(generator.PipelineError) as exc:
        run(job=job)

    assert exc.value.code == "llm_rate_limit"
    assert job.status == "failed"
    perf_row = db.get_perf_run(job.task_id)
    assert perf_row["ok"] is False
    assert perf_row["stages"]["content"]["status"] == "failed"
    assert llm.count("结果分析") == 3      # 并行 2 次 + 串行兜底 1 次
    assert not [p for p in env.iterdir() if p.is_dir()]  # 失败不留课件目录


def test_llm_error_marks_stage_failed(env, monkeypatch):
    llm = FakeLLM(fail_purposes={"outline": 1})
    monkeypatch.setattr(generator, "chat_json", llm)
    job = jobs.create(12)

    with pytest.raises(generator.PipelineError) as exc:
        run(job=job)

    assert exc.value.code == "llm_rate_limit"
    assert exc.value.status == 503
    row = db.get_perf_run(job.task_id)
    assert row["ok"] is False
    assert row["error_code"] == "llm_rate_limit"
    assert row["stages"]["outline"]["status"] == "failed"
    assert row["stages"]["content"]["status"] == "aborted"


def test_cancelled_job_stops_at_next_stage_boundary(env, fake):
    job = jobs.create(12)
    job.request_cancel()

    with pytest.raises(generator.PipelineError) as exc:
        run(job=job)

    assert exc.value.code == "cancelled"
    assert job.status == "cancelled"
    assert fake.calls == []
    assert db.get_perf_run(job.task_id)["error_code"] == "cancelled"


def test_failure_after_file_build_removes_deck_directory(env, fake, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(db, "save_deck", boom)

    with pytest.raises(generator.PipelineError) as exc:
        run()

    assert exc.value.code == "server_error"
    assert not [p for p in env.iterdir() if p.is_dir()]
