"""只读安全测试：执行质检前后，课件、文件、讲解与性能记录必须完全不变。"""

import hashlib
import importlib
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from helpers import build_slides

from app import config, db, perf


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "readonly.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)

    import app.main as module

    importlib.reload(module)
    with TestClient(module.app) as c:
        slides = build_slides()
        slides[1]["title"] = ""
        db.save_deck("d1", "legacy", "只读测试课件", "副标题", "零基础学生", "需求",
                     slides, "2026-12-11T00:00:00+00:00")
        db.save_lecture("d1", 0, [{"text": "讲封面", "target": "title"}])
        db.save_lecture("d1", 1, [{"text": "讲不存在的标题", "target": "title"}])

        deck_dir = tmp_path / "d1"
        deck_dir.mkdir()
        (deck_dir / "course.pptx").write_bytes(b"PK\x03\x04 fake pptx bytes")
        (deck_dir / "deck.json").write_text(
            json.dumps({"id": "d1", "title": "只读测试课件", "slides": slides}, ensure_ascii=False),
            encoding="utf-8",
        )

        rec = perf.PerfRecorder("model-x", "auto", prompt_chars=10)
        rec.stage_start("outline")
        rec.stage_end("outline")
        rec.finish(True, slides=len(slides), deck_id="d1")
        db.save_perf_run(rec.to_dict())
        yield c


def _snapshot(tmp_path):
    conn = sqlite3.connect(db.DB_PATH)
    try:
        qc_counts = (
            conn.execute("SELECT COUNT(*) FROM qc_reports").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM qc_issues").fetchone()[0],
        )
    finally:
        conn.close()
    return {
        "deck": db.get_deck("d1"),
        "lectures": db.list_lectures("d1"),
        "perf": db.list_perf_runs(50),
        "pptx": _sha256(tmp_path / "d1" / "course.pptx"),
        "deck_json": _sha256(tmp_path / "d1" / "deck.json"),
        "qc_counts": qc_counts,
    }


def test_qc_check_changes_nothing_but_qc_tables(client, tmp_path):
    before = _snapshot(tmp_path)

    res = client.post("/api/decks/d1/qc", json={"mode": "rule_only"})
    assert res.status_code == 200
    assert res.json()["issue_count"] == 2  # 缺标题 + 非法讲解 target

    after = _snapshot(tmp_path)

    assert after["deck"] == before["deck"]
    assert after["deck"]["slides"][1]["title"] == ""
    assert after["lectures"] == before["lectures"]
    assert after["perf"] == before["perf"]
    assert after["pptx"] == before["pptx"]
    assert after["deck_json"] == before["deck_json"]
    assert before["qc_counts"] == (0, 0)
    assert after["qc_counts"] == (1, 2)


def test_repeated_checks_only_add_qc_rows(client, tmp_path):
    client.post("/api/decks/d1/qc", json={"mode": "rule_only"})
    first = _snapshot(tmp_path)
    client.post("/api/decks/d1/qc", json={"mode": "rule_only"})
    second = _snapshot(tmp_path)

    assert second["deck"] == first["deck"]
    assert second["lectures"] == first["lectures"]
    assert second["perf"] == first["perf"]
    assert second["pptx"] == first["pptx"]
    assert second["deck_json"] == first["deck_json"]
    assert second["qc_counts"] == (2, 4)


def test_failed_report_save_does_not_touch_the_deck(client, tmp_path, monkeypatch):
    before = _snapshot(tmp_path)

    def boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(db, "save_qc_report", boom)
    res = client.post("/api/decks/d1/qc", json={"mode": "rule_only"})

    assert res.status_code == 500
    assert res.json()["detail"]["code"] == "qc_save_failed"

    after = _snapshot(tmp_path)
    assert after["deck"] == before["deck"]
    assert after["lectures"] == before["lectures"]
    assert after["perf"] == before["perf"]
    assert after["pptx"] == before["pptx"]
    assert after["deck_json"] == before["deck_json"]
    assert after["qc_counts"] == before["qc_counts"]


def test_reading_a_report_changes_nothing(client, tmp_path):
    report_id = client.post("/api/decks/d1/qc", json={"mode": "rule_only"}).json()["report_id"]
    before = _snapshot(tmp_path)

    assert client.get(f"/api/qc/{report_id}").status_code == 200

    after = _snapshot(tmp_path)
    assert after == before
