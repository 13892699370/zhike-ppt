"""质检数据表测试：初始化兼容、写入、查询与事务回滚。"""

import json
import sqlite3

import pytest

from app import db


@pytest.fixture()
def temp_db(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "qc.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)
    db.init_db()
    return tmp_path / "qc.db"


def _report(report_id="qc_1", deck_id="d1", issues=None):
    return (
        {
            "report_id": report_id,
            "deck_id": deck_id,
            "deck_fingerprint": "sha256:abc",
            "mode": "rule_only",
            "status": "completed",
            "rule_version": "2026-12-11.1",
            "issue_count": len(issues or []),
            "duration_ms": 12.5,
            "created_at": "2026-12-11T00:00:00+00:00",
            "summary": {"issue_count": len(issues or [])},
            "coverage": {"implemented_checks": 25, "llm_checks": 0},
        },
        issues or [],
    )


def _issue(issue_id="P4-001", **kw):
    base = {
        "issue_id": issue_id,
        "deck_id": "d1",
        "dimension": "page",
        "check": "P4",
        "severity": "major",
        "status": "confirmed",
        "source": "rule",
        "page_index": 1,
        "ref": "title",
        "ref_present": False,
        "what": "第2页缺少页面标题",
        "evidence": {"type": "missing_field", "field": "slides[1].title",
                     "actual_value": "", "expected": "非空页面标题"},
        "why": "页面缺少标题会影响教学内容识别和讲解定位",
        "suggestion": "补充简洁明确的标题",
        "fix_level": "confirm",
        "confidence": 1.0,
        "rule_id": "qc.rule.missing_slide_title",
        "rule_version": "2026-12-11.1",
    }
    base.update(kw)
    return base


def _tables(path):
    conn = sqlite3.connect(path)
    try:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def _schema(path, table):
    conn = sqlite3.connect(path)
    try:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def test_new_database_creates_qc_tables(temp_db):
    assert {"decks", "lectures", "perf_runs", "qc_reports", "qc_issues"} <= _tables(temp_db)


def test_old_database_is_upgraded_without_touching_old_tables(monkeypatch, tmp_path):
    path = tmp_path / "legacy.db"
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(db, "_migrate_files", lambda: None)

    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE decks (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, title TEXT NOT NULL,
            subtitle TEXT, audience TEXT NOT NULL DEFAULT '', prompt TEXT NOT NULL DEFAULT '',
            slide_count INTEGER NOT NULL DEFAULT 0, slides_json TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE lectures (
            deck_id TEXT NOT NULL, slide_index INTEGER NOT NULL,
            segments_json TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY (deck_id, slide_index)
        );
        CREATE TABLE perf_runs (
            task_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
            model TEXT NOT NULL DEFAULT '', thinking_mode TEXT NOT NULL DEFAULT '',
            prompt_chars INTEGER NOT NULL DEFAULT 0, ok INTEGER, error_code TEXT,
            slides INTEGER NOT NULL DEFAULT 0, deck_id TEXT, content_mode TEXT,
            total_ms REAL, retries INTEGER NOT NULL DEFAULT 0,
            llm_call_count INTEGER NOT NULL DEFAULT 0,
            stages_json TEXT NOT NULL, llm_calls_json TEXT NOT NULL
        );
        """
    )
    conn.execute(
        "INSERT INTO decks (id, owner_id, title, slides_json, created_at, updated_at) "
        "VALUES ('old1','legacy','旧课件','[]','t','t')"
    )
    conn.commit()
    conn.close()

    before = {t: _schema(path, t) for t in ("decks", "lectures", "perf_runs")}

    db.init_db()

    assert {"qc_reports", "qc_issues"} <= _tables(path)
    assert {t: _schema(path, t) for t in before} == before
    assert db.get_deck("old1")["title"] == "旧课件"


def test_repeated_initialization_is_safe(temp_db):
    db.init_db()
    db.init_db()
    assert {"qc_reports", "qc_issues"} <= _tables(temp_db)


def test_report_and_issues_roundtrip(temp_db):
    report, issues = _report(issues=[_issue(), _issue("L1-001", check="L1", dimension="lecture")])
    db.save_qc_report(report, issues)

    data = db.get_qc_report("qc_1")
    assert data["report_id"] == "qc_1"
    assert data["deck_id"] == "d1"
    assert data["rule_version"] == "2026-12-11.1"
    assert data["issue_count"] == 2
    assert data["duration_ms"] == 12.5
    assert data["coverage"]["implemented_checks"] == 25
    assert len(data["issues"]) == 2
    first = data["issues"][0]
    assert first["issue_id"] == "P4-001"
    assert first["check"] == "P4"
    assert first["page_index"] == 1 and first["ref"] == "title"
    assert first["ref_present"] is False
    assert first["evidence"]["type"] == "missing_field"
    assert first["rule_id"] == "qc.rule.missing_slide_title"


def test_unknown_report_returns_none(temp_db):
    assert db.get_qc_report("qc_missing") is None


def test_duplicate_issue_id_rolls_back_the_whole_report(temp_db):
    report, issues = _report(issues=[_issue(), _issue()])
    with pytest.raises(sqlite3.IntegrityError):
        db.save_qc_report(report, issues)

    assert db.get_qc_report("qc_1") is None
    conn = sqlite3.connect(temp_db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM qc_issues").fetchone()[0] == 0
    finally:
        conn.close()


def test_list_lectures_returns_raw_rows(temp_db):
    db.save_lecture("d1", 0, [{"text": "讲稿", "target": "title"}])
    db.save_lecture("d1", 2, [{"text": "讲稿2", "target": "point-0"}])
    db.save_lecture("other", 0, [{"text": "别的课件", "target": "title"}])

    rows = db.list_lectures("d1")
    assert [r["slide_index"] for r in rows] == [0, 2]
    assert all(r["deck_id"] == "d1" for r in rows)
    assert json.loads(rows[0]["segments_json"])[0]["target"] == "title"
    assert db.list_lectures("none") == []


def test_saving_report_does_not_touch_existing_tables(temp_db):
    db.save_deck("d1", "legacy", "课程", None, "零基础", "需求",
                 [{"layout": "cover", "title": "封面"}], "2026-01-01T00:00:00Z")
    db.save_lecture("d1", 0, [{"text": "讲稿", "target": "title"}])
    before_deck = db.get_deck("d1")
    before_lectures = db.list_lectures("d1")
    before_perf = db.list_perf_runs(50)

    report, issues = _report(issues=[_issue()])
    db.save_qc_report(report, issues)

    assert db.get_deck("d1") == before_deck
    assert db.list_lectures("d1") == before_lectures
    assert db.list_perf_runs(50) == before_perf
