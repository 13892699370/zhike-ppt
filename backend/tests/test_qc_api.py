"""质检只读接口测试：创建报告、读取报告、错误格式与排序。"""

import importlib
import json

import pytest
from fastapi.testclient import TestClient
from helpers import build_slides

from app import config, db


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "qc_api.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)

    import app.main as module

    importlib.reload(module)
    with TestClient(module.app) as c:
        db.save_deck(
            "clean01", "legacy", "无问题课件", None, "零基础学生", "需求",
            build_slides(), "2026-12-11T00:00:00+00:00",
        )
        broken = build_slides()
        for i in (1, 2, 3):
            broken[i]["title"] = ""
        db.save_deck(
            "broken1", "legacy", "缺标题课件", None, "零基础学生", "需求",
            broken, "2026-12-11T00:00:00+00:00",
        )
        db.save_lecture("broken1", 1, [
            {"text": "讲标题", "target": "title"},
            {"text": "讲要点", "target": "point-0"},
        ])
        yield c


def test_create_report_on_clean_deck(client):
    res = client.post("/api/decks/clean01/qc", json={"mode": "rule_only"})

    assert res.status_code == 200
    body = res.json()
    assert body["report_id"].startswith("qc_")
    assert body["deck_id"] == "clean01"
    assert body["status"] == "completed"
    assert body["mode"] == "rule_only"
    assert body["issue_count"] == 0
    assert body["duration_ms"] >= 0
    assert body["rule_version"] == "2026-12-11.2"
    assert body["deck_fingerprint"].startswith("sha256:")
    assert body["coverage"]["llm_checks"] == 0
    assert body["coverage"]["implemented_checks"] == 25
    assert body["summary"]["slide_count"] == 11


def test_create_report_on_deck_with_issues(client):
    res = client.post("/api/decks/broken1/qc", json={"mode": "rule_only"})

    assert res.status_code == 200
    body = res.json()
    assert body["issue_count"] == 4  # 3 个缺标题 + 1 个非法讲解 target
    assert body["summary"]["by_check"] == {"P4": 3, "L1": 1}
    assert body["summary"]["by_severity"] == {"critical": 0, "major": 4, "minor": 0}
    assert body["summary"]["by_dimension"] == {"page": 3, "lecture": 1}


def test_default_mode_is_rule_only(client):
    res = client.post("/api/decks/clean01/qc", json={})
    assert res.status_code == 200
    assert res.json()["mode"] == "rule_only"


def test_unknown_deck_returns_404(client):
    res = client.post("/api/decks/nosuch/qc", json={"mode": "rule_only"})

    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "not_found"
    assert "message" in res.json()["detail"]


def test_unsupported_mode_is_rejected_without_silent_downgrade(client):
    res = client.post("/api/decks/clean01/qc", json={"mode": "full"})

    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "unsupported_mode"
    # 不允许悄悄降级成 rule_only 并留下报告
    from app import db as db_module

    assert db_module.get_qc_report("qc_none") is None
    conn_rows = db_module.list_perf_runs(10)
    assert conn_rows == []


def test_get_report_returns_full_issues(client):
    report_id = client.post("/api/decks/broken1/qc", json={"mode": "rule_only"}).json()["report_id"]

    res = client.get(f"/api/qc/{report_id}")

    assert res.status_code == 200
    body = res.json()
    assert body["report_id"] == report_id
    assert body["issue_count"] == 4
    assert len(body["issues"]) == 4
    assert body["rule_version"] == "2026-12-11.2"

    issue = next(i for i in body["issues"] if i["check"] == "P4")
    assert issue["issue_id"] == "P4-001"
    assert issue["report_id"] == report_id
    assert issue["deck_id"] == "broken1"
    assert issue["dimension"] == "page"
    assert issue["severity"] == "major"
    assert issue["status"] == "confirmed"
    assert issue["source"] == "rule"
    assert issue["page_index"] == 1
    assert issue["ref"] == "title"
    assert issue["ref_present"] is False
    assert issue["evidence"]["type"] == "missing_field"
    assert issue["evidence"]["field"] == "slides[1].title"
    assert issue["evidence"]["quote"] is None
    assert issue["why"] and issue["suggestion"]
    assert issue["fix_level"] == "confirm"
    assert issue["confidence"] == 1.0
    assert issue["rule_id"] == "qc.rule.missing_slide_title"
    assert issue["rule_version"] == "2026-12-11.2"

    lecture = next(i for i in body["issues"] if i["check"] == "L1")
    assert lecture["evidence"]["type"] == "invalid_target"
    assert lecture["evidence"]["actual_value"] == "title"
    assert lecture["evidence"]["segment_index"] == 0
    assert "point-0" in lecture["evidence"]["allowed_targets"]


def test_report_issues_are_sorted_by_severity_then_page(client):
    report_id = client.post("/api/decks/broken1/qc", json={"mode": "rule_only"}).json()["report_id"]
    issues = client.get(f"/api/qc/{report_id}").json()["issues"]

    ranks = [{"critical": 0, "major": 1, "minor": 2}[i["severity"]] for i in issues]
    assert ranks == sorted(ranks)
    pages = [i["page_index"] for i in issues]
    assert pages == sorted(pages)


def test_unknown_report_returns_404(client):
    res = client.get("/api/qc/qc_does_not_exist")

    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "not_found"


def test_report_is_persisted_and_queryable_twice(client):
    report_id = client.post("/api/decks/broken1/qc", json={"mode": "rule_only"}).json()["report_id"]

    first = client.get(f"/api/qc/{report_id}").json()
    second = client.get(f"/api/qc/{report_id}").json()

    assert first == second


def test_qc_endpoint_does_not_create_perf_runs(client):
    client.post("/api/decks/broken1/qc", json={"mode": "rule_only"})
    assert client.get("/api/perf?limit=5").json()["runs"] == []
