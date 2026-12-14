"""M2 / M3：覆盖率状态与统计口径测试。

M2：没有任何适用对象的检查点不得记为 executed_passed。
M3：检查点统计、维度统计、覆盖率三者单位一致，unverified 来自真实检查结果。
"""

import json
from types import SimpleNamespace

import pytest
from helpers import build_slides, deck_json

from app import qc_rules
from app.qc_models import QCReportSummary
from app.schemas import CODE_MAX_LINES, DeckContent


def _deck(slides, title="测试课程"):
    """用生产链路同款方式构造课件：绕过 6~18 页限制，页数异常也要能检查。"""
    return qc_rules.deck_content_from_row({"title": title, "slides": slides})


def _run(deck, rows=()):
    return qc_rules.run_rule_check(deck, list(rows), "qc_test", "deck_test")


def _row(slide_index, segments, deck_id="deck_test", raw=None):
    return {
        "deck_id": deck_id,
        "slide_index": slide_index,
        "segments_json": raw if raw is not None else json.dumps(segments, ensure_ascii=False),
        "created_at": "2026-12-11T00:00:00+00:00",
    }


def _by_check(coverage):
    return {c["check"]: c for c in coverage["checks"]}


def assert_no_vacuous_pass(coverage):
    """核心不变量：没有适用对象就不能算通过；通过就必须真的检查过。"""
    for entry in coverage["checks"]:
        status = entry["status"]
        if entry["applicable_count"] == 0:
            assert status == "not_applicable", entry
            assert entry["issue_count"] == 0, entry
        if status == "executed_passed":
            assert entry["applicable_count"] > 0, entry
            assert entry["issue_count"] == 0, entry
            assert entry["unverified_count"] == 0, entry
        if status == "executed_with_issues":
            assert entry["applicable_count"] > 0, entry
            assert entry["issue_count"] > 0, entry
        if status == "unverified":
            assert entry["applicable_count"] > 0, entry
            assert entry["unverified_count"] > 0, entry
            assert entry["unverified_reason"], entry


def assert_statistics_are_consistent(coverage):
    checks = coverage["checks"]
    counts = {
        "executed_passed": 0, "executed_with_issues": 0,
        "not_applicable": 0, "unverified": 0, "not_implemented": 0,
    }
    for entry in checks:
        counts[entry["status"]] += 1

    summary = coverage["check_summary"]
    assert set(summary) == {"total_checks", *counts}
    assert summary["total_checks"] == len(checks) == len(qc_rules.IMPLEMENTED_CHECKS)
    for key, value in counts.items():
        assert summary[key] == value, key
    # 兼容字段：旧字段名与新字段名内容一致
    assert coverage["status_summary"] == summary

    dims = coverage["dimension_summary"]
    assert set(dims) == {
        "total_dimensions", "implemented_dimensions",
        "partially_implemented_dimensions", "not_implemented_dimensions",
    }
    assert dims["total_dimensions"] == (
        dims["implemented_dimensions"] + dims["partially_implemented_dimensions"]
        + dims["not_implemented_dimensions"]
    )
    # 维度统计里不能混进检查点数量
    assert dims["not_implemented_dimensions"] == len(coverage["unimplemented_dimensions"])

    rate = coverage["coverage_rate"]
    assert rate["denominator"] == summary["total_checks"] - counts["not_applicable"]
    assert rate["executed"] == counts["executed_passed"] + counts["executed_with_issues"]
    if rate["denominator"]:
        assert rate["rate"] == round(rate["executed"] / rate["denominator"], 4)
        assert rate["status"] == "computed"
    else:
        assert rate["rate"] is None
        assert rate["status"] == "not_applicable"
    assert rate["definition"]


# --- M2：十个边界场景 ---------------------------------------------------


def test_boundary_01_completely_empty_deck():
    deck = _deck([])
    issues, _, coverage = _run(deck)

    assert issues == []
    assert_no_vacuous_pass(coverage)
    assert_statistics_are_consistent(coverage)
    assert all(c["status"] == "not_applicable" for c in coverage["checks"])
    assert coverage["check_summary"]["executed_passed"] == 0
    assert coverage["coverage_rate"]["rate"] is None


def test_boundary_02_cover_only_deck():
    deck = _deck([
        {"layout": "cover", "title": "封面", "tagline": "一句话核心介绍"},
        {"layout": "cover", "title": "第二张封面", "tagline": "另一句话"},
    ])
    issues, _, coverage = _run(deck)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert_statistics_are_consistent(coverage)
    assert by["P1"]["applicable_count"] == 2 and by["P1"]["status"] == "executed_passed"
    assert by["P2"]["status"] == "executed_passed"
    # 没有任何正文页：正文规则必须是不适用，而不是通过
    for code in ("P3", "P4", "P5", "P6", "C1", "C9", "C10", "D1"):
        assert by[code]["status"] == "not_applicable", code
    # 整份结构规则仍然有适用对象（课件存在），并且确实发现了缺练习/答案页
    assert by["S1"]["status"] == "executed_with_issues"
    assert {i.check for i in issues} >= {"S1", "S2"}


def test_boundary_03_deck_without_cover():
    slides = build_slides()[1:]  # 去掉封面
    deck = _deck(slides)
    _, _, coverage = _run(deck)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["P1"]["status"] == "not_applicable"
    assert by["P2"]["status"] == "not_applicable"
    assert by["P1"]["applicable_count"] == 0
    assert by["P4"]["applicable_count"] == len(slides)


def test_boundary_04_body_only_deck():
    deck = _deck([
        {"layout": "bullets", "title": f"要点页{i}", "points": [{"text": "要点一"}, {"text": "要点二"}]}
        for i in range(6)
    ])
    issues, _, coverage = _run(deck)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["C8"]["applicable_count"] == 6 and by["C8"]["status"] == "executed_passed"
    assert by["C2"]["status"] == "not_applicable"   # 没有代码页
    assert by["C5"]["status"] == "not_applicable"   # 没有对比页
    assert by["P1"]["status"] == "not_applicable"
    assert any(i.check == "S1" for i in issues)


def test_boundary_05_deck_without_any_lecture_rows():
    deck = DeckContent.model_validate(deck_json())
    _, _, coverage = _run(deck, rows=[])
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["L1"]["status"] == "not_applicable"
    assert by["L2"]["status"] == "not_applicable"
    assert by["L1"]["applicable_count"] == 0 and by["L2"]["applicable_count"] == 0


def test_boundary_06_lecture_rows_all_out_of_range():
    deck = DeckContent.model_validate(deck_json())
    rows = [_row(99, [{"text": "x", "target": "title"}]), _row(-1, [{"text": "y", "target": "title"}])]
    issues, _, coverage = _run(deck, rows)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["L2"]["applicable_count"] == 2 and by["L2"]["status"] == "executed_with_issues"
    # 没有任何段落被真正校验过 target，L1 必须是不适用
    assert by["L1"]["applicable_count"] == 0 and by["L1"]["status"] == "not_applicable"
    assert all(i.check == "L2" for i in issues)


def test_boundary_07_lecture_rows_all_unparsable():
    deck = DeckContent.model_validate(deck_json())
    rows = [_row(0, None, raw="{不是 JSON"), _row(1, None, raw="[1, 2")]
    issues, _, coverage = _run(deck, rows)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["L2"]["status"] == "executed_with_issues"
    assert by["L1"]["status"] == "not_applicable"
    assert all(i.check == "L2" for i in issues)


def test_boundary_08_lecture_rows_without_any_checkable_segment():
    deck = DeckContent.model_validate(deck_json())
    rows = [
        _row(0, []),                                   # 空数组
        _row(1, ["纯字符串段落"]),                      # 段落不是对象
        _row(2, None, raw='{"not": "an array"}'),      # 不是数组
    ]
    issues, _, coverage = _run(deck, rows)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["L2"]["applicable_count"] == 3 and by["L2"]["status"] == "executed_with_issues"
    assert by["L1"]["applicable_count"] == 0 and by["L1"]["status"] == "not_applicable"
    assert all(i.check == "L2" for i in issues)


def test_boundary_09_applicable_objects_all_pass():
    deck = DeckContent.model_validate(deck_json())
    rows = [_row(1, [{"text": "讲情境", "target": "scenario"},
                     {"text": "讲要点", "target": "point-0"}])]
    issues, _, coverage = _run(deck, rows)
    by = _by_check(coverage)

    assert issues == []
    assert_no_vacuous_pass(coverage)
    assert_statistics_are_consistent(coverage)
    assert by["L1"]["applicable_count"] == 2 and by["L1"]["status"] == "executed_passed"
    assert by["L2"]["applicable_count"] == 1 and by["L2"]["status"] == "executed_passed"


def test_boundary_10_applicable_objects_with_issues():
    slides = build_slides()
    slides[1]["title"] = ""
    deck = _deck(slides)
    rows = [_row(1, [{"text": "讲不存在的元素", "target": "example"}])]
    issues, _, coverage = _run(deck, rows)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["P4"]["status"] == "executed_with_issues"
    assert by["L1"]["status"] == "executed_with_issues"
    assert by["L1"]["issue_count"] == 1
    assert {i.check for i in issues} >= {"P4", "L1"}


# --- unverified 来自真实检查结果 ---------------------------------------


def test_unverified_comes_from_real_check_results():
    """code 版式上限与裁剪上限同为 14 行：原始行数不可知，必须记为 unverified。"""
    slides = build_slides()
    slides[3]["code"] = {
        "language": "python",
        "content": "\n".join(f"print({i})" for i in range(CODE_MAX_LINES)),
        "output": "ok",
    }
    deck = _deck(slides)
    issues, _, coverage = _run(deck)
    by = _by_check(coverage)

    assert_no_vacuous_pass(coverage)
    assert by["P6"]["status"] == "unverified"
    assert by["P6"]["unverified_count"] == 1
    assert "裁剪" in by["P6"]["unverified_reason"]
    assert coverage["check_summary"]["unverified"] == 1
    assert not any(i.check == "P6" for i in issues)


def test_unverified_is_zero_only_when_nothing_is_unverifiable():
    deck = DeckContent.model_validate(deck_json())
    _, _, coverage = _run(deck)
    assert coverage["check_summary"]["unverified"] == 0
    assert all(c["unverified_count"] == 0 for c in coverage["checks"])


def test_result_layout_code_over_cap_is_still_detectable():
    """result 版式上限 8 行小于裁剪上限 14 行，超长仍然可以被检出。"""
    slides = build_slides()
    slides[4]["code"] = {
        "language": "python",
        "content": "\n".join(f"print({i})" for i in range(12)),
        "output": "ok",
    }
    deck = _deck(slides)
    issues, _, coverage = _run(deck)
    by = _by_check(coverage)

    assert any(i.check == "P6" for i in issues)
    assert by["P6"]["status"] == "executed_with_issues"


# --- M3：统计口径 -------------------------------------------------------


def test_check_and_dimension_summaries_use_separate_units():
    deck = DeckContent.model_validate(deck_json())
    _, _, coverage = _run(deck)

    assert_statistics_are_consistent(coverage)
    # 25 个检查点全部已实现；4 个未实现的是维度，不是检查点
    assert coverage["check_summary"]["not_implemented"] == 0
    assert coverage["dimension_summary"]["not_implemented_dimensions"] == 4
    assert coverage["implemented_checks"] == 25
    assert coverage["llm_checks"] == 0


def test_applicability_matches_issue_producing_checks():
    """任何产生问题的检查点都必须有适用对象，否则说明适用计数漏了判定条件。"""
    slides = build_slides()
    slides[1]["title"] = ""
    slides[2]["example"] = ""
    slides[3]["steps"] = []
    slides[6]["compare"] = {"a_name": "A", "b_name": "B", "rows": []}
    slides[7]["mistakes"] = []
    slides[9]["solutions"] = []
    slides[8]["points"] = [{"text": f"练习题{i}" * 3} for i in range(9)]
    slides[10] = {"layout": "bullets", "title": "要点页", "points": []}
    deck = _deck(slides)
    rows = [_row(1, [{"text": "x", "target": "code"}]),
            _row(99, [{"text": "y", "target": "title"}])]
    issues, _, coverage = _run(deck, rows)

    counts = {}
    for issue in issues:
        counts[issue.check] = counts.get(issue.check, 0) + 1
    by = _by_check(coverage)
    for code, n in counts.items():
        assert by[code]["applicable_count"] > 0, code
        assert by[code]["issue_count"] == n, code
        assert by[code]["status"] == "executed_with_issues", code
    assert set(counts) >= {"P4", "C2", "C3", "C5", "C7", "C8", "L1", "L2"}


def test_coverage_validates_against_typed_model():
    deck = DeckContent.model_validate(deck_json())
    _, summary, coverage = _run(deck)
    report = QCReportSummary(
        report_id="qc_test", deck_id="deck_test", deck_fingerprint="sha256:x",
        mode="rule_only", status="completed", issue_count=0, duration_ms=1.0,
        created_at="2026-12-11T00:00:00+00:00", rule_version="2026-12-11.2",
        coverage=coverage, summary=summary,
    )
    dumped = report.model_dump()
    assert dumped["coverage"]["check_summary"]["total_checks"] == 25
    assert dumped["coverage"]["coverage_rate"]["denominator"] >= 0


def test_legacy_coverage_without_new_fields_still_validates():
    """旧报告里已经落库的 coverage 没有 applicable_count 等新字段，仍必须能读出来。"""
    legacy_coverage = {
        "implemented_checks": 25,
        "rule_checks": 25,
        "llm_checks": 0,
        "unimplemented_dimensions": ["knowledge_accuracy", "teaching_method",
                                     "visual_review", "lecture_semantic_quality"],
        "implemented_dimension_names": ["code", "content", "lecture", "page", "structure"],
        "status_summary": {
            "executed_passed": 23, "executed_with_issues": 2,
            "not_applicable": 0, "not_implemented": 4, "unverified": 0,
        },
        "checks": [
            {"check": "P1", "rule_id": "qc.rule.cover_missing_tagline", "dimension": "page",
             "name": "封面缺少 tagline", "status": "executed_passed", "issue_count": 0},
        ],
    }
    report = QCReportSummary(
        report_id="qc_old", deck_id="d1", deck_fingerprint="sha256:x",
        mode="rule_only", status="completed", issue_count=2, duration_ms=None,
        created_at="2026-12-11T00:00:00+00:00", rule_version="2026-12-11.1",
        coverage=legacy_coverage, summary={"issue_count": 2},
    )
    assert report.coverage.check_summary.total_checks == 0
    assert report.coverage.checks[0].applicable_count == 0


def test_every_implemented_check_has_an_applicability_entry():
    deck = DeckContent.model_validate(deck_json())
    outcome = qc_rules.run_lecture_check(deck.slides, [], "qc_test", "deck_test")
    applicable = qc_rules.check_applicability(deck, outcome)
    assert set(applicable) == set(qc_rules.IMPLEMENTED_CHECKS)
    assert all(isinstance(v, int) and v >= 0 for v in applicable.values())


def test_empty_deck_engine_guard_returns_no_issues():
    """引擎对空课件直接返回空结果，不编造问题。"""
    outcome = qc_rules.run_deck_check(SimpleNamespace(slides=[], title=""), "qc_test", "deck_test")
    assert outcome.issues == []
    assert outcome.unverified == {}
