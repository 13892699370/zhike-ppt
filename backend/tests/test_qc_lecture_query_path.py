"""M1：讲解缓存在真实 SQL 查询路径下的检查行为。

db.list_lectures 用 WHERE deck_id=? 过滤，因此真实链路传入的行不可能属于其他课件。
本文件验证：
1. 真实查询只会读到当前课件的缓存（不扩大查询范围）。
2. deck_id 不匹配分支在真实链路下不会触发，它只是传入数据校验。
3. 页面越界、JSON 无法解析、非数组、空数组、段落非对象在真实链路下都能被检出。
"""

import json
import sqlite3

import pytest
from helpers import build_slides

from app import db, qc_rules


@pytest.fixture()
def temp_db(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "lecture_path.db")
    monkeypatch.setattr(db, "_migrate_files", lambda: None)
    db.init_db()
    db.save_deck("d1", "legacy", "课件一", None, "零基础", "需求",
                 build_slides(), "2026-12-11T00:00:00+00:00")
    db.save_deck("d2", "legacy", "课件二", None, "零基础", "需求",
                 build_slides(), "2026-12-11T00:00:00+00:00")
    return tmp_path / "lecture_path.db"


def _slides():
    from app.schemas import Slide

    return [Slide.model_validate(s) for s in build_slides()]


def _raw_insert(path, deck_id, slide_index, segments_json):
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO lectures (deck_id, slide_index, segments_json, created_at) "
            "VALUES (?,?,?,?)",
            (deck_id, slide_index, segments_json, "2026-12-11T00:00:00+00:00"),
        )
        conn.commit()
    finally:
        conn.close()


def test_query_only_returns_rows_of_the_requested_deck(temp_db):
    db.save_lecture("d1", 0, [{"text": "讲封面", "target": "title"}])
    db.save_lecture("d2", 0, [{"text": "别的课件", "target": "title"}])
    db.save_lecture("d2", 1, [{"text": "别的课件第二页", "target": "title"}])

    rows = db.list_lectures("d1")

    assert [r["slide_index"] for r in rows] == [0]
    assert {r["deck_id"] for r in rows} == {"d1"}
    assert all("别的课件" not in r["segments_json"] for r in rows)


def test_real_query_path_never_triggers_deck_mismatch_branch(temp_db):
    db.save_lecture("d1", 1, [{"text": "讲情境", "target": "scenario"}])
    db.save_lecture("d2", 1, [{"text": "别的课件", "target": "scenario"}])

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert outcome.issues == []
    assert outcome.rows_examined == 1
    assert outcome.segments_checked == 1


def test_real_query_path_detects_page_out_of_range(temp_db):
    _raw_insert(temp_db, "d1", 99, json.dumps([{"text": "x", "target": "title"}]))

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert [i.check for i in outcome.issues] == ["L2"]
    assert outcome.issues[0].page_index == 99
    assert outcome.segments_checked == 0


def test_real_query_path_detects_unparsable_json(temp_db):
    _raw_insert(temp_db, "d1", 1, "{不是 JSON")

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert [i.check for i in outcome.issues] == ["L2"]
    assert "无法解析" in outcome.issues[0].what


def test_real_query_path_detects_non_array_json(temp_db):
    _raw_insert(temp_db, "d1", 1, json.dumps({"not": "an array"}))

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert [i.check for i in outcome.issues] == ["L2"]
    assert "不是数组" in outcome.issues[0].what


def test_real_query_path_detects_empty_array(temp_db):
    _raw_insert(temp_db, "d1", 1, "[]")

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert [i.check for i in outcome.issues] == ["L2"]
    assert outcome.issues[0].severity == "minor"
    assert outcome.segments_checked == 0


def test_real_query_path_detects_non_object_segment(temp_db):
    _raw_insert(temp_db, "d1", 1, json.dumps(["纯字符串段落"]))

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert [i.check for i in outcome.issues] == ["L2"]
    assert "不是对象" in outcome.issues[0].what
    assert outcome.segments_checked == 0


def test_real_query_path_detects_invalid_target(temp_db):
    db.save_lecture("d1", 1, [{"text": "讲不存在的元素", "target": "code"}])

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert [i.check for i in outcome.issues] == ["L1"]
    assert outcome.issues[0].evidence.actual_value == "code"
    assert outcome.segments_checked == 1


def test_checking_one_deck_does_not_read_other_deck_cache(temp_db):
    db.save_lecture("d1", 1, [{"text": "本课件", "target": "scenario"}])
    db.save_lecture("d2", 1, [{"text": "别的课件", "target": "code"}])  # 若被读到会报 L1

    rows = db.list_lectures("d1")
    outcome = qc_rules.run_lecture_check(_slides(), rows, "qc_test", "d1")

    assert outcome.issues == []
    assert all("别的课件" not in r["segments_json"] for r in rows)
