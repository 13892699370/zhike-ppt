"""H1 契约测试：后端 allowed_targets 必须与 SlideView.tsx 的真实渲染条件一致。

期望值在 target_cases.required_cases() 里人工写死，逐条对应 SlideView.tsx 的渲染分支，
不从 allowed_targets 反推，因此后端写错时这些用例会失败。

与真实 DOM 的逐例比对见 test_qc_targets_ssr.py。
"""

import pytest
from target_cases import build_matrix_cases, required_cases

from app.lecture import allowed_targets
from app.schemas import Slide

REQUIRED = required_cases()


def _refs(raw):
    return allowed_targets(Slide.model_validate(raw))


@pytest.mark.parametrize("case", REQUIRED, ids=[c["name"] for c in REQUIRED])
def test_allowed_targets_matches_written_contract(case):
    assert set(_refs(case["slide"])) == set(case["expected"]), case["name"]


def test_required_cases_cover_all_17_task_scenarios():
    """任务书 3.4 的 17 类场景必须都有对应用例，避免遗漏。"""
    prefixes = {c["name"].split("_")[0] for c in REQUIRED}
    for i in range(1, 18):
        assert f"req{i:02d}" in prefixes, f"缺少第 {i} 类场景"


def test_allowed_targets_never_returns_duplicates():
    for case in build_matrix_cases():
        refs = _refs(case["slide"])
        assert len(refs) == len(set(refs)), case["name"]


def test_allowed_targets_only_returns_known_ref_shapes():
    known_singles = {"title", "tagline", "subtitle", "scenario", "example",
                     "explanation", "code", "output", "note"}
    known_prefixes = ("point-", "step-", "row-")
    for case in build_matrix_cases():
        for ref in _refs(case["slide"]):
            assert ref in known_singles or ref.startswith(known_prefixes), (case["name"], ref)


def test_cover_always_exposes_title_even_when_both_titles_are_empty():
    """封面标题回退到 deckTitle，元素始终渲染；后端不能因为 title 为空就不给 title。"""
    slide = Slide.model_validate({"layout": "cover", "title": ""})
    assert "title" in allowed_targets(slide)


def test_body_page_without_title_does_not_expose_title():
    """正文页标题为空时前端不渲染 h2，后端不得给 title。"""
    slide = Slide.model_validate({"layout": "bullets", "title": "", "points": [{"text": "要点"}]})
    assert "title" not in allowed_targets(slide)


def test_page_without_any_renderable_element_returns_empty_list():
    """没有任何可高亮元素时返回空列表，而不是编造一个 target。"""
    slide = Slide.model_validate({"layout": "bullets", "title": ""})
    assert allowed_targets(slide) == []


def test_empty_optional_strings_are_not_treated_as_present():
    slide = Slide.model_validate({
        "layout": "concept", "title": "T",
        "explanation": "", "example": "", "note": "", "scenario": "",
    })
    assert set(allowed_targets(slide)) == {"title"}


def test_code_layout_switches_prefix_between_steps_and_points():
    with_steps = Slide.model_validate({"layout": "code", "title": "T", "steps": [{"text": "s"}],
                                       "points": [{"text": "p"}]})
    assert set(allowed_targets(with_steps)) == {"title", "step-0"}

    without_steps = Slide.model_validate({"layout": "code", "title": "T", "points": [{"text": "p"}]})
    assert set(allowed_targets(without_steps)) == {"title", "point-0"}
