"""任务状态与性能统计接口测试。"""

import importlib

import pytest
from fastapi.testclient import TestClient
from helpers import FakeLLM

from app import config, db, generator, qc


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(config, "GENERATE_BATCH_SIZE", 0)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)
    llm = FakeLLM()
    monkeypatch.setattr(generator, "chat_json", llm)
    monkeypatch.setattr(qc, "chat_json", llm)

    import app.main as module

    importlib.reload(module)
    module.MAX_CONCURRENT_GENERATE = 1
    with TestClient(module.app) as c:
        c.llm = llm
        yield c


def test_generate_returns_task_id_and_job_state(client):
    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学"})

    assert res.status_code == 200
    task_id = res.headers["X-Task-Id"]
    deck = res.json()

    job = client.get(f"/api/jobs/{task_id}").json()
    assert job["task_id"] == task_id
    assert job["status"] == "succeeded"
    assert job["deck_id"] == deck["id"]
    assert job["slides"] == len(deck["slides"])
    assert job["llm_call_count"] == 2
    by_name = {s["name"]: s for s in job["stages"]}
    assert by_name["topic_analysis"]["status"] == "skipped"
    assert by_name["outline"]["status"] == "done"
    assert by_name["file_build"]["ms"] >= 0
    assert all("label" in s for s in job["stages"])


def test_job_state_survives_registry_eviction(client):
    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学"})
    task_id = res.headers["X-Task-Id"]

    from app import jobs

    jobs._jobs.clear()  # 模拟进程重启：内存任务表丢失

    job = client.get(f"/api/jobs/{task_id}").json()
    assert job["status"] == "succeeded"
    assert job["deck_id"] == res.json()["id"]


def test_unknown_job_returns_404(client):
    res = client.get("/api/jobs/does-not-exist")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "not_found"


def test_cancel_on_finished_job_is_a_noop(client):
    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学"})
    task_id = res.headers["X-Task-Id"]

    cancel = client.post(f"/api/jobs/{task_id}/cancel")
    assert cancel.status_code == 200
    assert cancel.json() == {"ok": False, "status": "succeeded"}


def test_cancel_unknown_job_returns_404(client):
    assert client.post("/api/jobs/nope/cancel").status_code == 404


def test_perf_endpoint_returns_runs_and_summary(client):
    client.post("/api/generate", json={"prompt": "Python print() 入门教学"})

    data = client.get("/api/perf?limit=5").json()

    assert len(data["runs"]) == 1
    run = data["runs"][0]
    assert run["ok"] is True
    assert run["content_mode"] == "single"
    assert run["llm_call_count"] == 2
    assert run["stages"]["outline"]["status"] == "done"
    assert data["summary"]["runs"] == 1
    assert data["summary"]["succeeded"] == 1
    assert data["summary"]["failure_rate"] == 0.0
    assert data["summary"]["total_ms"]["n"] == 1


def test_failed_generation_is_recorded_in_perf(client, monkeypatch):
    from app.llm import LLMError

    async def boom(system, user, *, purpose="generic", on_call=None):
        raise LLMError("llm_timeout", "AI 请求超时，请稍后重试。")

    monkeypatch.setattr(generator, "chat_json", boom)

    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学"})

    assert res.status_code == 503
    assert res.json()["detail"]["code"] == "llm_timeout"
    run = client.get("/api/perf?limit=1").json()["runs"][0]
    assert run["ok"] is False
    assert run["error_code"] == "llm_timeout"
    assert run["stages"]["outline"]["status"] == "failed"


def test_client_supplied_task_id_is_used(client):
    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学", "task_id": "myTask01"})

    assert res.status_code == 200
    assert res.headers["X-Task-Id"] == "myTask01"
    assert client.get("/api/jobs/myTask01").json()["status"] == "succeeded"


def test_duplicate_task_id_is_rejected(client):
    first = client.post("/api/generate", json={"prompt": "Python print() 入门教学", "task_id": "dup0001"})
    assert first.status_code == 200

    second = client.post("/api/generate", json={"prompt": "Python print() 入门教学", "task_id": "dup0001"})

    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "duplicate_task"


def test_invalid_task_id_is_rejected(client):
    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学", "task_id": "bad id!"})

    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "invalid_input"
    assert client.llm.calls == []


def test_cancel_during_generation_stops_the_job(client, monkeypatch):
    """生成进行中取消：任务真实中止、不落库课件、状态为 cancelled。"""
    import threading
    import time

    llm = FakeLLM(delay=0.6)
    monkeypatch.setattr(generator, "chat_json", llm)
    monkeypatch.setattr(qc, "chat_json", llm)

    def cancel_later():
        time.sleep(0.3)
        client.post("/api/jobs/cancelme1/cancel")

    worker = threading.Thread(target=cancel_later)
    worker.start()
    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学", "task_id": "cancelme1"})
    worker.join()

    assert res.status_code == 499
    assert res.json()["detail"]["code"] == "cancelled"
    job = client.get("/api/jobs/cancelme1").json()
    assert job["status"] == "cancelled"
    assert job["error_code"] == "cancelled"
    # 取消后不应该留下课件记录
    assert client.get("/api/decks").json()["decks"] == []
