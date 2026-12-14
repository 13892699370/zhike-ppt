"""QC 接口异常信息安全测试（批次 0.1 · 第七章）。

客户端只允许拿到通用错误信息；服务端日志必须保留完整堆栈。
响应里不得出现内部路径、SQL、堆栈或任何密钥配置。
"""

import importlib
import logging
import sqlite3

import pytest
from fastapi.testclient import TestClient
from helpers import build_slides

from app import config, db

SENSITIVE_MARKERS = [
    "F:\\tz", "F:/tz", "backend/app", "app/db.py", "SELECT", "INSERT",
    "Traceback", "sk-secret", "API_KEY", "sqlite3",
]


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "qc_errors.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)

    import app.main as module

    importlib.reload(module)
    with TestClient(module.app) as c:
        db.save_deck("d1", "legacy", "异常测试课件", None, "零基础学生", "需求",
                     build_slides(), "2026-12-11T00:00:00+00:00")
        yield c


def _assert_clean_response(res, code):
    assert res.status_code == 500
    body = res.json()
    assert body["detail"]["code"] == code
    assert body["detail"]["message"]
    raw = res.text
    for marker in SENSITIVE_MARKERS:
        assert marker not in raw, f"响应泄露了 {marker}: {raw}"


def test_check_failure_returns_generic_message_and_logs_traceback(client, monkeypatch, caplog):
    import app.main as module

    def boom(*args, **kwargs):
        raise RuntimeError(
            "F:\\tz\\backend\\app\\qc_rules.py 失败：SELECT * FROM decks; API_KEY=sk-secret"
        )

    monkeypatch.setattr(module, "run_rule_check", boom)

    with caplog.at_level(logging.ERROR, logger="zhike"):
        res = client.post("/api/decks/d1/qc", json={"mode": "rule_only"})

    _assert_clean_response(res, "qc_check_failed")
    # 服务端仍保留排查所需的完整堆栈
    records = [r for r in caplog.records if r.name == "zhike"]
    assert records and records[-1].exc_info is not None
    assert "RuntimeError" in caplog.text
    assert "qc_rules.py" in caplog.text


def test_save_failure_returns_generic_message_and_logs_traceback(client, monkeypatch, caplog):
    def boom(*args, **kwargs):
        raise sqlite3.OperationalError(
            "database is locked: INSERT INTO qc_reports ... at F:\\tz\\backend\\app\\db.py"
        )

    monkeypatch.setattr(db, "save_qc_report", boom)

    with caplog.at_level(logging.ERROR, logger="zhike"):
        res = client.post("/api/decks/d1/qc", json={"mode": "rule_only"})

    _assert_clean_response(res, "qc_save_failed")
    records = [r for r in caplog.records if r.name == "zhike"]
    assert records and records[-1].exc_info is not None
    assert "OperationalError" in caplog.text


def test_lecture_read_failure_is_handled_separately(client, monkeypatch, caplog):
    def boom(*args, **kwargs):
        raise sqlite3.DatabaseError("SELECT deck_id FROM lectures WHERE deck_id=?")

    monkeypatch.setattr(db, "list_lectures", boom)

    with caplog.at_level(logging.ERROR, logger="zhike"):
        res = client.post("/api/decks/d1/qc", json={"mode": "rule_only"})

    _assert_clean_response(res, "qc_lecture_read_failed")
    records = [r for r in caplog.records if r.name == "zhike"]
    assert records and records[-1].exc_info is not None


def test_failed_check_does_not_leave_partial_report(client, monkeypatch):
    import app.main as module

    def boom(*args, **kwargs):
        raise RuntimeError("内部错误 F:\\tz\\backend")

    monkeypatch.setattr(module, "run_rule_check", boom)
    res = client.post("/api/decks/d1/qc", json={"mode": "rule_only"})

    assert res.status_code == 500
    conn = sqlite3.connect(db.DB_PATH)
    try:
        assert conn.execute("SELECT COUNT(*) FROM qc_reports").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM qc_issues").fetchone()[0] == 0
    finally:
        conn.close()


def test_normal_response_shape_is_unchanged(client):
    res = client.post("/api/decks/d1/qc", json={"mode": "rule_only"})

    assert res.status_code == 200
    body = res.json()
    assert set(body) == {
        "report_id", "deck_id", "deck_fingerprint", "mode", "status",
        "issue_count", "duration_ms", "created_at", "rule_version",
        "coverage", "summary",
    }
