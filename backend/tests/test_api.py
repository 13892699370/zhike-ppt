import importlib

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError


@pytest.fixture()
def main(monkeypatch, tmp_path):
    from app import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)
    import app.main as module

    importlib.reload(module)
    return module


def test_generate_is_rejected_when_concurrency_limit_is_zero(main):
    main.MAX_CONCURRENT_GENERATE = 0
    client = TestClient(main.app)
    res = client.post("/api/generate", json={"prompt": "Python print() 入门教学"})
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "busy"


def test_generate_slot_is_released_after_success(main, monkeypatch):
    main.MAX_CONCURRENT_GENERATE = 1

    async def fake_impl(req):
        return {"id": "abc", "title": "t", "subtitle": None, "audience": "a",
                "prompt": req.prompt, "slides": [], "created_at": "2026-01-01T00:00:00Z"}

    monkeypatch.setattr(main, "_generate_impl", fake_impl)
    client = TestClient(main.app)
    for _ in range(3):
        res = client.post("/api/generate", json={"prompt": "Python print() 入门教学"})
        assert res.status_code == 200
    assert main._generating == 0


def test_list_decks_returns_only_cover_slide(main):
    from app import db

    db.init_db()
    slides = [
        {"layout": "cover", "title": "第一页"},
        {"layout": "points", "title": "第二页", "points": [{"text": "要点"}]},
    ]
    db.save_deck("d1", "legacy", "课程", None, "零基础", "需求", slides, "2026-01-01T00:00:00Z")

    rows = db.list_decks()
    assert len(rows) == 1
    assert rows[0]["cover_slide"] == {"layout": "cover", "title": "第一页"}
    assert rows[0]["slide_count"] == 2


def test_rename_rejects_blank_title():
    from app.schemas import RenameRequest

    with pytest.raises(ValidationError):
        RenameRequest(title="   ")
    assert RenameRequest(title="  新的课程名  ").title == "新的课程名"
