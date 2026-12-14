"""H1 用例集：后端 allowed_targets 与前端真实 SSR 共用同一批样本。

样本以"后端校验后的 Slide"为准：前端拿到的永远是经过 Slide 校验的数据，
因此比对前必须先过一遍 Slide.model_validate 再 model_dump，
否则会把后端根本不会产出的数据送进前端，比较结果没有意义。
"""

from typing import Any, Dict, List

LAYOUTS = [
    "cover", "bullets", "code", "summary", "exercise", "intro", "objectives",
    "concept", "result", "case", "compare", "flow", "mistakes", "answer",
]

DECK_TITLE = "课程总标题"
AUDIENCE = "零基础学生"

CODE: Dict[str, Any] = {"language": "python", "content": "print(1)", "output": "1"}
CODE_NO_OUTPUT: Dict[str, Any] = {"language": "python", "content": "print(1)", "output": None}


def points(n: int) -> List[Dict[str, Any]]:
    return [{"text": f"要点{i}"} for i in range(n)]


def steps(n: int) -> List[Dict[str, Any]]:
    return [{"text": f"步骤{i}"} for i in range(n)]


def rows(n: int) -> List[Dict[str, Any]]:
    return [{"aspect": f"维度{i}", "a": "a", "b": "b"} for i in range(n)]


def mistakes(n: int) -> List[Dict[str, Any]]:
    return [{"wrong": f"错{i}", "fix": "对", "why": "因"} for i in range(n)]


def solutions(n: int) -> List[Dict[str, Any]]:
    return [{"q": f"题{i}", "a": "答", "why": "思"} for i in range(n)]


def flow(n: int) -> List[Dict[str, Any]]:
    return [{"label": f"步{i}", "desc": "描述"} for i in range(n)]


def compare(n: int) -> Dict[str, Any]:
    return {"a_name": "A", "b_name": "B", "rows": rows(n)}


def structured(layout: str, n: int) -> Dict[str, Any]:
    """给结构化版式补上它真正会渲染的内容。"""
    if layout == "compare":
        return {"compare": compare(n)}
    if layout == "flow":
        return {"flow": flow(n)}
    if layout == "mistakes":
        return {"mistakes": mistakes(n)}
    if layout == "answer":
        return {"solutions": solutions(n)}
    if layout == "code":
        return {"steps": steps(n)}
    return {}


def full_fields() -> Dict[str, Any]:
    """把所有字段都塞满：后端多报会在这里暴露。"""
    return {
        "points": points(3),
        "steps": steps(3),
        "flow": flow(3),
        "mistakes": mistakes(3),
        "solutions": solutions(3),
        "compare": compare(3),
        "code": dict(CODE),
        "explanation": "整体解释文字",
        "note": "底部提示",
        "scenario": "情境导入文字",
        "example": "具体例子文字",
        "subtitle": "副标题文字",
        "tagline": "一句话核心介绍",
    }


def build_matrix_cases() -> List[Dict[str, Any]]:
    """全版式 × 全变体矩阵，用于与真实 SSR 逐例比对。"""
    out: List[Dict[str, Any]] = []

    def add(name: str, slide: Dict[str, Any], deck_title: str = DECK_TITLE) -> None:
        out.append({
            "name": name, "slide": slide, "deckTitle": deck_title,
            "audience": AUDIENCE, "index": 0, "total": 1,
        })

    for layout in LAYOUTS:
        add(f"{layout}::bare", {"layout": layout, "title": "T"})
        add(f"{layout}::bare_no_title", {"layout": layout, "title": ""})
        add(f"{layout}::full", {"layout": layout, "title": "T", **full_fields()})
        add(f"{layout}::full_no_title", {"layout": layout, "title": "", **full_fields()})
        add(f"{layout}::points0", {"layout": layout, "title": "T", "points": []})
        add(f"{layout}::points1", {"layout": layout, "title": "T", "points": points(1)})
        add(f"{layout}::points4", {"layout": layout, "title": "T", "points": points(4)})
        add(f"{layout}::points8", {"layout": layout, "title": "T", "points": points(8)})
        add(f"{layout}::code_no_output", {"layout": layout, "title": "T", "code": dict(CODE_NO_OUTPUT)})
        add(f"{layout}::note_only", {"layout": layout, "title": "T", "note": "提示"})
        add(f"{layout}::empty_strings", {
            "layout": layout, "title": "T", "note": "", "scenario": "",
            "example": "", "explanation": "", "tagline": "", "subtitle": "",
        })
        add(f"{layout}::steps_only", {"layout": layout, "title": "T", "steps": steps(4)})
        add(f"{layout}::steps_and_points", {
            "layout": layout, "title": "T", "steps": steps(7), "points": points(7),
        })
        add(f"{layout}::scenario", {"layout": layout, "title": "T", "scenario": "情境", **structured(layout, 2)})
        add(f"{layout}::example", {"layout": layout, "title": "T", "example": "例子", **structured(layout, 2)})
        add(f"{layout}::explanation", {"layout": layout, "title": "T", "explanation": "解释", **structured(layout, 2)})
        add(f"{layout}::at_cap", {"layout": layout, "title": "T", "points": points(6), **structured(layout, 5)})
        add(f"{layout}::over_cap", {"layout": layout, "title": "T", "points": points(9), **structured(layout, 9)})

    for layout in LAYOUTS:
        if layout in ("code", "result", "case"):
            continue
        add(f"noncode_with_code::{layout}", {"layout": layout, "title": "T", "code": dict(CODE), **structured(layout, 2)})

    for layout in ("compare", "flow", "mistakes", "answer"):
        add(f"empty_struct::{layout}", {"layout": layout, "title": "T", "points": points(3)})
        add(f"empty_struct_note::{layout}", {"layout": layout, "title": "T", "points": points(3), "note": "提示"})
        add(f"null_struct::{layout}", {
            "layout": layout, "title": "T", "points": points(2),
            "compare": None, "flow": [], "mistakes": [], "solutions": [],
        })

    add("cover::only_tagline", {"layout": "cover", "title": "封面", "tagline": "一句话"})
    add("cover::only_subtitle", {"layout": "cover", "title": "封面", "subtitle": "副标题"})
    add("cover::both", {"layout": "cover", "title": "封面", "tagline": "一句话", "subtitle": "副标题"})
    add("cover::empty_title_deck_title", {"layout": "cover", "title": "", "tagline": "一句话"})
    add("cover::empty_title_no_deck_title", {"layout": "cover", "title": ""}, deck_title="")
    add("cover::neither", {"layout": "cover", "title": "封面"})
    return out


def required_cases() -> List[Dict[str, Any]]:
    """任务书 3.4 要求的 17 类场景，附带人工写死的期望 target 集合。

    期望值按 SlideView.tsx 的真实渲染条件逐条推导，不从 allowed_targets 反推，
    因此后端实现写错时这些用例会失败。
    """
    return [
        # 1 封面只有 tagline
        {"name": "req01_cover_only_tagline", "deck_title": DECK_TITLE,
         "slide": {"layout": "cover", "title": "封面", "tagline": "一句话"},
         "expected": ["title", "tagline"]},
        # 2 封面只有 subtitle
        {"name": "req02_cover_only_subtitle", "deck_title": DECK_TITLE,
         "slide": {"layout": "cover", "title": "封面", "subtitle": "副标题"},
         "expected": ["title", "subtitle"]},
        # 3 封面两者同时存在：只渲染 tagline
        {"name": "req03_cover_both", "deck_title": DECK_TITLE,
         "slide": {"layout": "cover", "title": "封面", "tagline": "一句话", "subtitle": "副标题"},
         "expected": ["title", "tagline"]},
        # 4 封面标题为空但存在 deckTitle 回退：title 元素仍然渲染
        {"name": "req04_cover_title_falls_back_to_deck_title", "deck_title": DECK_TITLE,
         "slide": {"layout": "cover", "title": "", "tagline": "一句话"},
         "expected": ["title", "tagline"]},
        {"name": "req04b_cover_title_and_deck_title_both_empty", "deck_title": "",
         "slide": {"layout": "cover", "title": ""},
         "expected": ["title"]},
        # 5 summary 页有 note：summary 版式不渲染 note
        {"name": "req05_summary_with_note", "deck_title": DECK_TITLE,
         "slide": {"layout": "summary", "title": "总结", "points": points(3), "note": "提示"},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        # 6 summary 页没有 note
        {"name": "req06_summary_without_note", "deck_title": DECK_TITLE,
         "slide": {"layout": "summary", "title": "总结", "points": points(3)},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        # 7 不同版式分别包含 scenario
        {"name": "req07_scenario_intro", "deck_title": DECK_TITLE,
         "slide": {"layout": "intro", "title": "T", "scenario": "情境"},
         "expected": ["title", "scenario"]},
        {"name": "req07_scenario_case", "deck_title": DECK_TITLE,
         "slide": {"layout": "case", "title": "T", "scenario": "情境"},
         "expected": ["title", "scenario"]},
        {"name": "req07_scenario_not_rendered_on_objectives", "deck_title": DECK_TITLE,
         "slide": {"layout": "objectives", "title": "T", "scenario": "情境", "points": points(2)},
         "expected": ["title", "point-0", "point-1"]},
        {"name": "req07_scenario_not_rendered_on_compare", "deck_title": DECK_TITLE,
         "slide": {"layout": "compare", "title": "T", "scenario": "情境", "compare": compare(2)},
         "expected": ["title", "row-0", "row-1"]},
        # 8 不同版式分别包含 example
        {"name": "req08_example_concept", "deck_title": DECK_TITLE,
         "slide": {"layout": "concept", "title": "T", "example": "例子"},
         "expected": ["title", "example"]},
        {"name": "req08_example_case_without_code", "deck_title": DECK_TITLE,
         "slide": {"layout": "case", "title": "T", "example": "例子"},
         "expected": ["title", "example"]},
        {"name": "req08_example_case_with_code_not_rendered", "deck_title": DECK_TITLE,
         "slide": {"layout": "case", "title": "T", "example": "例子", "code": dict(CODE)},
         "expected": ["title", "code", "output"]},
        {"name": "req08_example_case_with_scenario_not_rendered", "deck_title": DECK_TITLE,
         "slide": {"layout": "case", "title": "T", "example": "例子", "scenario": "情境"},
         "expected": ["title", "scenario"]},
        {"name": "req08_example_not_rendered_on_intro", "deck_title": DECK_TITLE,
         "slide": {"layout": "intro", "title": "T", "example": "例子"},
         "expected": ["title"]},
        # 9 不同版式分别包含 explanation
        {"name": "req09_explanation_concept", "deck_title": DECK_TITLE,
         "slide": {"layout": "concept", "title": "T", "explanation": "解释"},
         "expected": ["title", "explanation"]},
        {"name": "req09_explanation_code", "deck_title": DECK_TITLE,
         "slide": {"layout": "code", "title": "T", "explanation": "解释", "steps": steps(2)},
         "expected": ["title", "explanation", "step-0", "step-1"]},
        {"name": "req09_explanation_result", "deck_title": DECK_TITLE,
         "slide": {"layout": "result", "title": "T", "explanation": "解释"},
         "expected": ["title", "explanation"]},
        {"name": "req09_explanation_flow", "deck_title": DECK_TITLE,
         "slide": {"layout": "flow", "title": "T", "explanation": "解释", "flow": flow(2)},
         "expected": ["title", "explanation", "step-0", "step-1"]},
        {"name": "req09_explanation_not_rendered_on_intro", "deck_title": DECK_TITLE,
         "slide": {"layout": "intro", "title": "T", "explanation": "解释"},
         "expected": ["title"]},
        # 10 code 版式包含 code
        {"name": "req10_code_layout_with_code", "deck_title": DECK_TITLE,
         "slide": {"layout": "code", "title": "T", "code": dict(CODE), "steps": steps(3)},
         "expected": ["title", "step-0", "step-1", "step-2", "code", "output"]},
        {"name": "req10_code_layout_without_output", "deck_title": DECK_TITLE,
         "slide": {"layout": "code", "title": "T", "code": dict(CODE_NO_OUTPUT), "steps": steps(1)},
         "expected": ["title", "step-0", "code"]},
        # 11 非 code 版式带 code 字段但前端不渲染
        {"name": "req11_code_not_rendered_on_intro", "deck_title": DECK_TITLE,
         "slide": {"layout": "intro", "title": "T", "code": dict(CODE)},
         "expected": ["title"]},
        {"name": "req11_code_not_rendered_on_concept", "deck_title": DECK_TITLE,
         "slide": {"layout": "concept", "title": "T", "code": dict(CODE)},
         "expected": ["title"]},
        {"name": "req11_code_not_rendered_on_summary", "deck_title": DECK_TITLE,
         "slide": {"layout": "summary", "title": "T", "code": dict(CODE), "points": points(1)},
         "expected": ["title", "point-0"]},
        {"name": "req11_code_rendered_on_result", "deck_title": DECK_TITLE,
         "slide": {"layout": "result", "title": "T", "code": dict(CODE)},
         "expected": ["title", "code", "output"]},
        # 12 points 达到不同版式上限
        {"name": "req12_intro_at_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "intro", "title": "T", "points": points(3)},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        {"name": "req12_objectives_at_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "objectives", "title": "T", "points": points(4)},
         "expected": ["title", "point-0", "point-1", "point-2", "point-3"]},
        {"name": "req12_bullets_at_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "bullets", "title": "T", "points": points(5)},
         "expected": ["title", "point-0", "point-1", "point-2", "point-3", "point-4"]},
        {"name": "req12_summary_at_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "summary", "title": "T", "points": points(6)},
         "expected": ["title", "point-0", "point-1", "point-2", "point-3", "point-4", "point-5"]},
        # 13 points 超过前端实际渲染上限
        {"name": "req13_intro_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "intro", "title": "T", "points": points(7)},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        {"name": "req13_objectives_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "objectives", "title": "T", "points": points(7)},
         "expected": ["title", "point-0", "point-1", "point-2", "point-3"]},
        {"name": "req13_bullets_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "bullets", "title": "T", "points": points(8)},
         "expected": ["title", "point-0", "point-1", "point-2", "point-3", "point-4"]},
        {"name": "req13_summary_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "summary", "title": "T", "points": points(9)},
         "expected": ["title", "point-0", "point-1", "point-2", "point-3", "point-4", "point-5"]},
        {"name": "req13_code_points_without_steps", "deck_title": DECK_TITLE,
         "slide": {"layout": "code", "title": "T", "points": points(8)},
         "expected": ["title", "point-0", "point-1", "point-2", "point-3", "point-4", "point-5"]},
        {"name": "req13_code_steps_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "code", "title": "T", "steps": steps(9)},
         "expected": ["title", "step-0", "step-1", "step-2", "step-3", "step-4", "step-5"]},
        # 14 空 compare 内容触发默认 points
        {"name": "req14_empty_compare", "deck_title": DECK_TITLE,
         "slide": {"layout": "compare", "title": "T", "points": points(3)},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        {"name": "req14_empty_compare_with_note", "deck_title": DECK_TITLE,
         "slide": {"layout": "compare", "title": "T", "points": points(3), "note": "提示"},
         "expected": ["title", "point-0", "point-1", "point-2", "note"]},
        # 15 空 flow 内容触发默认 points
        {"name": "req15_empty_flow", "deck_title": DECK_TITLE,
         "slide": {"layout": "flow", "title": "T", "points": points(3)},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        {"name": "req15_empty_flow_with_note", "deck_title": DECK_TITLE,
         "slide": {"layout": "flow", "title": "T", "points": points(3), "note": "提示"},
         "expected": ["title", "point-0", "point-1", "point-2", "note"]},
        # 16 空 mistakes 内容触发默认 points
        {"name": "req16_empty_mistakes", "deck_title": DECK_TITLE,
         "slide": {"layout": "mistakes", "title": "T", "points": points(3)},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        {"name": "req16_empty_mistakes_with_note", "deck_title": DECK_TITLE,
         "slide": {"layout": "mistakes", "title": "T", "points": points(3), "note": "提示"},
         "expected": ["title", "point-0", "point-1", "point-2", "note"]},
        # 17 空 answer 内容触发默认 points
        {"name": "req17_empty_answer", "deck_title": DECK_TITLE,
         "slide": {"layout": "answer", "title": "T", "points": points(3)},
         "expected": ["title", "point-0", "point-1", "point-2"]},
        {"name": "req17_empty_answer_with_note", "deck_title": DECK_TITLE,
         "slide": {"layout": "answer", "title": "T", "points": points(3), "note": "提示"},
         "expected": ["title", "point-0", "point-1", "point-2", "note"]},
        # 结构化内容超上限
        {"name": "extra_compare_rows_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "compare", "title": "T", "compare": compare(7)},
         "expected": ["title", "row-0", "row-1", "row-2", "row-3", "row-4"]},
        {"name": "extra_mistakes_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "mistakes", "title": "T", "mistakes": mistakes(6)},
         "expected": ["title", "row-0", "row-1", "row-2", "row-3"]},
        {"name": "extra_answer_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "answer", "title": "T", "solutions": solutions(6)},
         "expected": ["title", "row-0", "row-1", "row-2", "row-3"]},
        {"name": "extra_flow_over_cap", "deck_title": DECK_TITLE,
         "slide": {"layout": "flow", "title": "T", "flow": flow(7)},
         "expected": ["title", "step-0", "step-1", "step-2", "step-3", "step-4"]},
        # 正文页标题为空：不渲染 title 元素
        {"name": "extra_body_without_title", "deck_title": DECK_TITLE,
         "slide": {"layout": "bullets", "title": "", "points": points(1)},
         "expected": ["point-0"]},
        # result 版式不渲染 note
        {"name": "extra_result_note_not_rendered", "deck_title": DECK_TITLE,
         "slide": {"layout": "result", "title": "T", "note": "提示", "points": points(1)},
         "expected": ["title", "point-0"]},
        # case 版式渲染 note
        {"name": "extra_case_note", "deck_title": DECK_TITLE,
         "slide": {"layout": "case", "title": "T", "note": "提示"},
         "expected": ["title", "note"]},
    ]
