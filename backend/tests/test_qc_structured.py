"""结构化规则引擎测试：23 条旧规则回归、新旧一致性、讲解 target 检查。"""

import json
from pathlib import Path

import pytest
from helpers import build_slides, deck_json

from app import qc_rules
from app.qc import check_deck
from app.qc_models import RULE_VERSION, IssueEvidence, QCIssue
from app.schemas import DeckContent, Slide

BENCH_DIR = Path(__file__).resolve().parent.parent / "bench_results"


def _clean_deck() -> DeckContent:
    return DeckContent.model_validate(deck_json())


def _mutated(index: int, **changes) -> DeckContent:
    """复制标准无问题课件，只改第 index 页的若干字段。"""
    data = deck_json()
    slide = data["slides"][index]
    for key, value in changes.items():
        if value is _REMOVE:
            slide.pop(key, None)
        else:
            slide[key] = value
    return DeckContent.model_validate(data)


class _Remove:
    pass


_REMOVE = _Remove()


def _by_check(issues, check):
    return [i for i in issues if i.check == check]


def _check(deck: DeckContent):
    return qc_rules.check_deck_structured(deck, "qc_test", "deck_test")


def test_clean_deck_has_no_issues():
    deck = _clean_deck()
    assert check_deck(deck) == []
    assert _check(deck) == []


def test_every_issue_carries_rule_version_and_unique_id():
    deck = _mutated(1, title="")
    issues = _check(deck)
    assert issues
    assert {i.rule_version for i in issues} == {RULE_VERSION}
    assert len({i.issue_id for i in issues}) == len(issues)
    assert all(i.source == "rule" and i.status == "confirmed" for i in issues)
    assert all(i.deck_id == "deck_test" for i in issues)


def test_no_duplicate_issue_for_same_rule_and_field():
    """同一规则在同一页同一字段上只能产生一条 Issue。"""
    deck = _mutated(1, title="", explanation="很长的解释" * 40)
    issues = _check(deck)
    keys = [(i.check, i.page_index, i.evidence.field) for i in issues]
    assert len(keys) == len(set(keys))


# --- 23 条旧规则逐条回归 -------------------------------------------------


def test_p1_cover_missing_tagline():
    deck = _mutated(0, tagline=_REMOVE)
    hit = _by_check(_check(deck), "P1")
    assert len(hit) == 1
    it = hit[0]
    assert it.page_index == 0 and it.ref == "tagline" and it.ref_present is False
    assert it.dimension == "page" and it.severity == "minor"
    assert it.evidence.type == "missing_field"
    assert it.evidence.field == "slides[0].tagline"
    assert it.evidence.quote is None
    assert it.rule_id == "qc.rule.cover_missing_tagline"


def test_p2_cover_missing_title():
    data = deck_json()
    data["title"] = ""
    data["slides"][0]["title"] = ""
    deck = DeckContent.model_validate(data)
    hit = _by_check(_check(deck), "P2")
    assert len(hit) == 1
    assert hit[0].page_index == 0 and hit[0].ref == "title"
    assert hit[0].severity == "major"
    assert hit[0].evidence.field == "slides[0].title"


def test_p2_not_triggered_when_deck_title_exists():
    deck = _mutated(0, title="")
    assert _by_check(_check(deck), "P2") == []


def test_p3_text_truncated():
    """concept 版式真实渲染 explanation，因此被截断时 ref_present 为 True。"""
    deck = _mutated(2, explanation="很长的解释" * 40)
    hit = _by_check(_check(deck), "P3")
    assert len(hit) == 1
    it = hit[0]
    assert it.page_index == 2 and it.ref == "explanation" and it.ref_present is True
    assert it.evidence.type == "limit_exceeded"
    assert it.evidence.limit == 170
    assert it.evidence.actual_value.endswith("…")


def test_p3_ref_present_false_when_layout_does_not_render_the_field():
    """intro 版式不渲染 explanation，截断问题仍然上报，但 ref_present 必须为 False。

    这是批次 0.1 的契约修正：ref_present 表示元素真实存在于页面上，
    不再因为字段有值就判定为存在。
    """
    deck = _mutated(1, explanation="很长的解释" * 40)
    hit = _by_check(_check(deck), "P3")
    assert len(hit) == 1
    assert hit[0].ref == "explanation" and hit[0].ref_present is False


def test_p3_ref_present_follows_layout_for_every_text_field():
    """逐字段核对：只有该版式真实渲染的字段，ref_present 才为 True。"""
    expectations = [
        (1, "scenario", True),    # intro 渲染 scenario
        (1, "note", True),        # intro 渲染 note
        (2, "example", True),     # concept 渲染 example
        (5, "scenario", True),    # case 渲染 scenario
        (5, "example", False),    # case 有 scenario 时不渲染 example
        (10, "note", False),      # summary 不渲染 note
    ]
    for index, field, present in expectations:
        deck = _mutated(index, **{field: "很长的文字" * 60})
        hit = _by_check(_check(deck), "P3")
        if not hit:
            continue
        assert hit[0].ref == field
        assert hit[0].ref_present is present, (index, field)


def test_p3_has_no_ref_for_fields_without_lecture_ref():
    """en_title / category / level 等字段在 SlideView 上没有 data-lecture-ref，不给 ref。"""
    deck = _mutated(1, category="很长的分类名称" * 20)
    hit = _by_check(_check(deck), "P3")
    assert len(hit) == 1
    assert hit[0].ref is None and hit[0].ref_present is None


def test_p3_never_runs_on_cover_page():
    """旧规则在封面页 continue，截断检查不覆盖封面；新引擎保持一致。"""
    deck = _mutated(0, en_title="很长的英文标题" * 20)
    assert _by_check(_check(deck), "P3") == []
    assert any("截断" in x for x in check_deck(deck)) is False


def test_p4_missing_slide_title():
    deck = _mutated(1, title="")
    hit = _by_check(_check(deck), "P4")
    assert len(hit) == 1
    it = hit[0]
    assert it.page_index == 1 and it.ref == "title" and it.ref_present is False
    assert it.severity == "major"
    assert it.evidence.type == "missing_field"
    assert it.evidence.actual_value == ""
    assert it.evidence.quote is None


def test_p5_points_exceed_cap():
    deck = _mutated(1, points=[{"text": f"导入要点{i}" * 3} for i in range(6)])
    hit = _by_check(_check(deck), "P5")
    assert len(hit) == 1
    it = hit[0]
    assert it.page_index == 1
    assert it.evidence.type == "limit_exceeded"
    assert it.evidence.limit == 3 and it.evidence.actual == 6
    # 第一条放不下的要点就是 point-3，它当前不在页面上
    assert it.ref == "point-3" and it.ref_present is False


def test_p6_code_lines_exceed_cap():
    """code 版式的上限与 schemas 的裁剪上限同为 14 行，只有 result/case 能触发。"""
    deck = _mutated(4, code={"language": "python", "content": "\n".join(["print(1)"] * 12),
                             "output": "1"})
    hit = _by_check(_check(deck), "P6")
    assert len(hit) == 1
    assert hit[0].page_index == 4
    assert hit[0].evidence.limit == 8 and hit[0].evidence.actual == 12
    assert hit[0].ref == "code" and hit[0].ref_present is True


def test_p6_never_triggers_on_code_layout():
    deck = _mutated(3, code={"language": "python", "content": "\n".join(["print(1)"] * 20),
                             "output": "1"})
    assert _by_check(_check(deck), "P6") == []


def test_c1_empty_content():
    deck = _mutated(1, scenario=_REMOVE, points=[{"text": "短要点"}])
    hit = _by_check(_check(deck), "C1")
    assert len(hit) == 1
    assert hit[0].page_index == 1 and hit[0].dimension == "content"
    assert hit[0].severity == "major"
    assert hit[0].evidence.type == "missing_field"


def test_c2_code_missing_steps():
    deck = _mutated(3, steps=[{"text": "只有一条解析"}])
    hit = _by_check(_check(deck), "C2")
    assert len(hit) == 1
    assert hit[0].page_index == 3 and hit[0].ref == "step-0"
    assert hit[0].evidence.actual_value == "1 条"


def test_c3_concept_missing_example():
    deck = _mutated(2, example=_REMOVE)
    hit = _by_check(_check(deck), "C3")
    assert len(hit) == 1
    assert hit[0].page_index == 2 and hit[0].ref == "example"
    assert hit[0].ref_present is False


def test_c4_answer_missing_solutions():
    deck = _mutated(9, solutions=[])
    hit = _by_check(_check(deck), "C4")
    assert len(hit) == 1
    assert hit[0].page_index == 9 and hit[0].ref == "row-0"
    # 答案为空时不触发题数不一致
    assert _by_check(_check(deck), "S4") == []


def test_c5_compare_missing_rows():
    deck = _mutated(6, compare={"a_name": "A", "b_name": "B", "rows": []})
    hit = _by_check(_check(deck), "C5")
    assert len(hit) == 1
    assert hit[0].page_index == 6 and hit[0].ref == "row-0"


def test_c6_flow_missing_steps():
    deck = _mutated(1, layout="flow", flow=[], points=[], scenario=_REMOVE)
    hit = _by_check(_check(deck), "C6")
    assert len(hit) == 1
    assert hit[0].page_index == 1 and hit[0].ref == "step-0"


def test_c7_mistakes_missing_items():
    deck = _mutated(7, mistakes=[])
    hit = _by_check(_check(deck), "C7")
    assert len(hit) == 1
    assert hit[0].page_index == 7 and hit[0].ref == "row-0"


def test_c8_bullets_missing_points():
    deck = _mutated(1, layout="bullets", points=[], scenario=_REMOVE)
    hit = _by_check(_check(deck), "C8")
    assert len(hit) == 1
    assert hit[0].page_index == 1 and hit[0].ref == "point-0"


def test_c9_duplicate_explanation():
    data = deck_json()
    data["slides"][5]["explanation"] = data["slides"][4]["explanation"]
    deck = DeckContent.model_validate(data)
    hit = _by_check(_check(deck), "C9")
    assert len(hit) == 1
    it = hit[0]
    assert it.page_index == 5
    assert it.evidence.type == "duplicate"
    assert it.evidence.other_page_index == 4
    assert it.evidence.quote == deck.slides[4].explanation


def test_c10_duplicate_points():
    data = deck_json()
    data["slides"][5]["points"] = json.loads(json.dumps(data["slides"][4]["points"]))
    deck = DeckContent.model_validate(data)
    hit = _by_check(_check(deck), "C10")
    assert len(hit) == 1
    assert hit[0].page_index == 5
    assert hit[0].evidence.other_page_index == 4


def test_d1_code_missing_output():
    deck = _mutated(3, code={"language": "python", "content": "print('hi')", "output": None})
    hit = _by_check(_check(deck), "D1")
    assert len(hit) == 1
    assert hit[0].page_index == 3 and hit[0].ref == "output"
    assert hit[0].dimension == "code" and hit[0].ref_present is False


def test_s1_missing_exercise_page():
    data = deck_json()
    del data["slides"][8]
    deck = DeckContent.model_validate(data)
    hit = _by_check(_check(deck), "S1")
    assert len(hit) == 1
    assert hit[0].page_index is None and hit[0].ref is None
    assert hit[0].evidence.type == "structural"


def test_s2_missing_answer_page():
    data = deck_json()
    del data["slides"][9]
    deck = DeckContent.model_validate(data)
    hit = _by_check(_check(deck), "S2")
    assert len(hit) == 1
    assert hit[0].page_index is None


def test_s3_exercise_not_followed_by_answer():
    data = deck_json()
    data["slides"][8], data["slides"][9] = data["slides"][9], data["slides"][8]
    deck = DeckContent.model_validate(data)
    hit = _by_check(_check(deck), "S3")
    assert len(hit) == 1
    assert hit[0].page_index == 9
    assert "summary" in hit[0].evidence.actual_value


def test_s4_question_answer_count_mismatch():
    deck = _mutated(9, solutions=[{"q": "练习题一", "a": "答案一", "why": "解析一" * 8}])
    hit = _by_check(_check(deck), "S4")
    assert len(hit) == 1
    assert hit[0].page_index == 8
    assert hit[0].evidence.actual_value == "2 题 / 1 题"


def test_s5_last_page_not_summary():
    deck = _mutated(10, layout="bullets")
    hit = _by_check(_check(deck), "S5")
    assert len(hit) == 1
    assert hit[0].page_index == 10
    assert hit[0].evidence.actual_value == "bullets"


def test_s6_missing_concept_or_case_page():
    data = deck_json()
    for idx in (2, 3, 5):
        data["slides"][idx] = {
            "layout": "bullets", "title": f"改写页{idx}",
            "points": [{"text": "要点一" * 8}, {"text": "要点二" * 8}],
        }
    deck = DeckContent.model_validate(data)
    hit = _by_check(_check(deck), "S6")
    assert len(hit) == 1
    assert hit[0].page_index is None


# --- 新旧一致性 ---------------------------------------------------------


def _page_keys_old(issues):
    """把旧字符串里的页码取出来，用于与结构化结果对照（仅测试内解析）。"""
    keys = []
    for text in issues:
        if text.startswith("第"):
            num = text.split("页")[0][1:]
            keys.append(int(num) - 1)
        else:
            keys.append(None)
    return sorted(k for k in keys if k is not None), sum(1 for k in keys if k is None)


def _page_keys_new(issues):
    return sorted(i.page_index for i in issues if i.page_index is not None), sum(
        1 for i in issues if i.page_index is None
    )


def _assert_equivalent(deck: DeckContent):
    old = check_deck(deck)
    new = qc_rules.check_deck_structured(deck, "qc_test", "deck_test")
    assert len(old) == len(new), (old, [(i.check, i.what) for i in new])
    assert _page_keys_old(old) == _page_keys_new(new)


def test_new_engine_matches_old_on_mutated_decks():
    for index in range(11):
        _assert_equivalent(_mutated(index, title=""))
        _assert_equivalent(_mutated(index, explanation="很长的解释" * 40))
    _assert_equivalent(_clean_deck())


@pytest.mark.skipif(not list(BENCH_DIR.glob("*.deck.json")), reason="bench_results 不存在")
def test_new_engine_matches_old_on_bench_decks():
    files = sorted(BENCH_DIR.glob("*.deck.json"))
    assert len(files) == 27
    for path in files:
        raw = json.loads(path.read_text(encoding="utf-8"))
        deck = DeckContent.model_validate(
            {"title": raw["title"], "subtitle": raw.get("subtitle"),
             "audience": raw.get("audience", ""), "slides": raw["slides"]}
        )
        _assert_equivalent(deck)


# --- 讲解 target 检查 ---------------------------------------------------


def _slide(**kw) -> Slide:
    base = {"layout": "bullets", "title": "要点页", "points": [{"text": "要点一"}, {"text": "要点二"}]}
    base.update(kw)
    return Slide.model_validate(base)


def _rows(slide_index, segments, deck_id="deck_test"):
    return [{"deck_id": deck_id, "slide_index": slide_index,
             "segments_json": json.dumps(segments, ensure_ascii=False), "created_at": "x"}]


def test_lecture_valid_targets_produce_no_issue():
    slides = [_slide()]
    rows = _rows(0, [{"text": "讲标题", "target": "title"},
                     {"text": "讲要点一", "target": "point-0"},
                     {"text": "讲要点二", "target": "point-1"}])
    assert qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test") == []


def test_lecture_invalid_target():
    slides = [_slide()]
    rows = _rows(0, [{"text": "讲不存在的元素", "target": "code"}])
    hit = qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test")
    assert len(hit) == 1
    it = hit[0]
    assert it.check == "L1" and it.dimension == "lecture"
    assert it.page_index == 0 and it.ref is None
    assert it.evidence.type == "invalid_target"
    assert it.evidence.actual_value == "code"
    assert it.evidence.segment_index == 0
    assert it.evidence.allowed_targets == ["title", "point-0", "point-1"]
    assert it.rule_id == "qc.rule.lecture_invalid_target"


def test_lecture_missing_target():
    slides = [_slide()]
    rows = _rows(0, [{"text": "没有 target"}])
    hit = qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test")
    assert len(hit) == 1
    assert hit[0].check == "L1"
    assert hit[0].evidence.note == "target 字段缺失"
    assert hit[0].evidence.actual_value is None


def test_lecture_empty_target():
    slides = [_slide()]
    rows = _rows(0, [{"text": "空 target", "target": "   "}])
    hit = qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test")
    assert len(hit) == 1
    assert hit[0].check == "L1"
    assert hit[0].evidence.note == "target 为空"


def test_lecture_empty_segments():
    slides = [_slide()]
    hit = qc_rules.check_lecture_targets(slides, _rows(0, []), "qc_test", "deck_test")
    assert len(hit) == 1
    assert hit[0].check == "L2" and hit[0].severity == "minor"
    assert hit[0].evidence.type == "missing_field"


def test_lecture_page_not_exists():
    slides = [_slide()]
    hit = qc_rules.check_lecture_targets(slides, _rows(5, [{"text": "x", "target": "title"}]),
                                         "qc_test", "deck_test")
    assert len(hit) == 1
    assert hit[0].check == "L2" and hit[0].severity == "major"
    assert hit[0].page_index == 5


def test_lecture_multiple_invalid_targets_have_unique_ids():
    slides = [_slide()]
    rows = _rows(0, [{"text": "a", "target": "code"}, {"text": "b", "target": "note"},
                     {"text": "c", "target": "title"}])
    hit = qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test")
    assert len(hit) == 2
    assert {i.issue_id for i in hit} == {"L1-001", "L1-002"}
    assert [i.evidence.segment_index for i in hit] == [0, 1]


def test_lecture_deck_mismatch_is_input_validation_not_sql_detectable():
    """deck_id 不匹配分支只对传入数据生效。

    db.list_lectures 用 WHERE deck_id=? 过滤，真实查询链路不会返回其他课件的缓存，
    因此该分支在接口链路上不可达；保留它是为了防止未来其他调用方把别的课件的
    缓存传进来。真实查询路径下的行为见 tests/test_qc_lecture_query_path.py。
    """
    slides = [_slide()]
    rows = _rows(0, [{"text": "x", "target": "title"}], deck_id="other_deck")
    hit = qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test")
    assert len(hit) == 1
    assert hit[0].check == "L2"
    assert hit[0].evidence.actual_value == "other_deck"


def test_lecture_broken_json_is_reported():
    slides = [_slide()]
    rows = [{"deck_id": "deck_test", "slide_index": 0, "segments_json": "{不是 JSON",
             "created_at": "x"}]
    hit = qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test")
    assert len(hit) == 1
    assert hit[0].check == "L2"


def test_lecture_title_target_on_page_without_title():
    slides = [_slide(title="")]
    rows = _rows(0, [{"text": "讲标题", "target": "title"}])
    hit = qc_rules.check_lecture_targets(slides, rows, "qc_test", "deck_test")
    assert len(hit) == 1
    assert hit[0].check == "L1"
    assert "title" not in hit[0].evidence.allowed_targets


# --- 证据与模型约束 -----------------------------------------------------


def test_missing_field_evidence_rejects_fake_quote():
    with pytest.raises(ValueError):
        IssueEvidence(type="missing_field", field="slides[1].title", quote="伪造的原文")


def test_text_quote_evidence_requires_quote():
    with pytest.raises(ValueError):
        IssueEvidence(type="text_quote")


def test_invalid_target_evidence_requires_allowed_targets():
    with pytest.raises(ValueError):
        IssueEvidence(type="invalid_target", actual_value="code")


def test_issue_rejects_unknown_source():
    with pytest.raises(ValueError):
        QCIssue(
            issue_id="X-001", report_id="qc_test", dimension="page", check="X",
            severity="major", status="confirmed", source="llm", what="w",
            evidence=IssueEvidence(type="structural"), why="y", suggestion="s",
            fix_level="confirm", rule_id="qc.rule.x",
        )


def test_coverage_reports_unimplemented_dimensions():
    deck = _clean_deck()
    issues, summary, coverage = qc_rules.run_rule_check(deck, [], "qc_test", "deck_test")
    assert issues == []
    assert coverage["llm_checks"] == 0
    assert coverage["rule_checks"] == len(qc_rules.IMPLEMENTED_CHECKS)
    assert coverage["implemented_checks"] == len(qc_rules.IMPLEMENTED_CHECKS)
    assert coverage["unimplemented_dimensions"] == [
        "knowledge_accuracy", "teaching_method", "visual_review", "lecture_semantic_quality",
    ]
    # 没有讲解缓存时，讲解检查只能算不适用，不能算通过
    by_check = {c["check"]: c for c in coverage["checks"]}
    assert by_check["L1"]["status"] == "not_applicable"
    assert by_check["L2"]["status"] == "not_applicable"
    assert by_check["P4"]["status"] == "executed_passed"
    # 本页课件没有 flow / bullets 页，这两条同样不适用
    assert by_check["C6"]["status"] == "not_applicable"
    assert by_check["C8"]["status"] == "not_applicable"
    # status_summary 与 check_summary 内容一致，且单位统一为检查点个数
    expected = {
        "total_checks": 25,
        "executed_passed": 21,
        "executed_with_issues": 0,
        "not_applicable": 4,
        "unverified": 0,
        "not_implemented": 0,
    }
    assert coverage["check_summary"] == expected
    assert coverage["status_summary"] == expected
    # 维度统计的单位是维度个数，不再混进检查点数量
    assert coverage["dimension_summary"] == {
        "total_dimensions": 9,
        "implemented_dimensions": 5,
        "partially_implemented_dimensions": 0,
        "not_implemented_dimensions": 4,
    }
    rate = coverage["coverage_rate"]
    assert rate["executed"] == 21 and rate["denominator"] == 21
    assert rate["rate"] == 1.0 and rate["status"] == "computed"
    assert "这不是质量评分" in rate["definition"]
    assert summary["issue_count"] == 0
    assert summary["slide_count"] == len(deck.slides)


def test_coverage_status_matches_actual_issues():
    """任何产生问题的检查点都必须有适用对象；没有适用对象的检查点不得记为通过。"""
    deck = _mutated(1, title="")
    lecture_rows = [
        {"deck_id": "deck_test", "slide_index": 1, "segments_json": json.dumps(
            [{"text": "讲不存在的元素", "target": "example"}], ensure_ascii=False)},
    ]
    issues, _, coverage = qc_rules.run_rule_check(deck, lecture_rows, "qc_test", "deck_test")

    counts = {}
    for it in issues:
        counts[it.check] = counts.get(it.check, 0) + 1

    by_check = {c["check"]: c for c in coverage["checks"]}
    for code, entry in by_check.items():
        if counts.get(code):
            assert entry["applicable_count"] > 0, code
            assert entry["status"] == "executed_with_issues", code
            assert entry["issue_count"] == counts[code], code
        elif entry["applicable_count"] == 0:
            assert entry["status"] == "not_applicable", code
        else:
            assert entry["status"] in ("executed_passed", "unverified"), code
    assert by_check["P4"]["status"] == "executed_with_issues"
    assert by_check["L1"]["status"] == "executed_with_issues"
    assert by_check["L2"]["status"] == "executed_passed"


def test_sort_issues_orders_by_severity_then_page():
    deck = _mutated(1, title="")
    issues = _check(deck)
    ordered = qc_rules.sort_issues(issues)
    ranks = [{"critical": 0, "major": 1, "minor": 2}[i.severity] for i in ordered]
    assert ranks == sorted(ranks)


def test_implemented_checks_cover_all_23_old_rules():
    """旧规则 23 条 + 讲解 target + 讲解缓存可用性 = 25 个检查点。"""
    assert len(qc_rules.IMPLEMENTED_CHECKS) == 25
    assert len({s.rule_id for s in qc_rules.RULE_SPECS.values()}) == 25


def test_build_slides_helper_still_matches_engine():
    deck = DeckContent.model_validate(
        {"title": "测试课程", "audience": "零基础学生", "slides": build_slides()}
    )
    assert _check(deck) == []
