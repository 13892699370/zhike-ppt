"""内容规则测试：显示上限、质检与讲解高亮目标必须三处一致。"""

from app.lecture import allowed_targets
from app.limits import FLOW_CAP, MISTAKE_CAP, POINT_CAPS, ROW_CAP, SOLUTION_CAP, STEP_CAPS
from app.qc import check_deck, merge_outline_titles, normalize_deck
from app.schemas import DeckContent, Outline, Slide


def _deck(slides: list) -> DeckContent:
    # DeckContent 要求至少 6 页，这里用填充页补齐，测试只关心前面的目标页
    while len(slides) < 6:
        i = len(slides)
        slides.append(
            {"layout": "bullets", "title": f"填充页{i}",
             "points": [{"text": f"填充要点{i}"}, {"text": f"填充要点{i}补充"}]}
        )
    return DeckContent.model_validate(
        {"title": "测试课件", "audience": "零基础学生", "slides": slides}
    )


def test_normalize_trims_points_to_layout_cap():
    deck = _deck(
        [
            {"layout": "cover", "title": "封面", "tagline": "一句话"},
            {"layout": "intro", "title": "导入", "scenario": "情境" * 20,
             "points": [{"text": f"要点{i}"} for i in range(8)]},
            {"layout": "summary", "title": "总结", "points": [{"text": f"小结{i}"} for i in range(9)]},
        ]
    )
    normalize_deck(deck)
    assert len(deck.slides[1].points) == POINT_CAPS["intro"]
    assert len(deck.slides[2].points) == POINT_CAPS["summary"]


def test_normalize_trims_steps_rows_and_code():
    deck = _deck(
        [
            {"layout": "cover", "title": "封面", "tagline": "一句话"},
            {"layout": "code", "title": "代码", "explanation": "解释",
             "code": {"language": "python", "content": "\n".join(["print(1)"] * 30), "output": "1"},
             "steps": [{"text": f"步骤{i}"} for i in range(12)]},
            {"layout": "compare", "title": "对比",
             "compare": {"a_name": "A", "b_name": "B",
                         "rows": [{"aspect": f"维度{i}", "a": "a", "b": "b"} for i in range(9)]}},
            {"layout": "summary", "title": "总结", "points": [{"text": "小结"}]},
        ]
    )
    normalize_deck(deck)
    assert len(deck.slides[1].steps) == STEP_CAPS["code"]
    assert len(deck.slides[1].code.content.split("\n")) == 14
    assert len(deck.slides[2].compare.rows) == ROW_CAP


def test_check_deck_flags_truncated_text():
    deck = _deck(
        [
            {"layout": "cover", "title": "封面", "tagline": "一句话"},
            {"layout": "bullets", "title": "要点", "explanation": "很长的解释" * 40,
             "points": [{"text": "要点一"}, {"text": "要点二"}]},
            {"layout": "summary", "title": "总结", "points": [{"text": "小结"}]},
        ]
    )
    issues = check_deck(deck)
    assert any("截断" in x for x in issues), issues


def test_check_deck_flags_missing_exercise_and_answer():
    deck = _deck(
        [
            {"layout": "cover", "title": "封面", "tagline": "一句话"},
            {"layout": "bullets", "title": "要点", "points": [{"text": "要点一"}, {"text": "要点二"}]},
            {"layout": "summary", "title": "总结", "points": [{"text": "小结"}]},
        ]
    )
    issues = check_deck(deck)
    assert any("课堂练习" in x for x in issues)
    assert any("答案解析" in x for x in issues)


def test_allowed_targets_respect_layout_caps():
    slide = Slide.model_validate(
        {
            "layout": "intro",
            "title": "导入",
            "scenario": "情境说明",
            "points": [{"text": f"要点{i}"} for i in range(8)],
        }
    )
    targets = allowed_targets(slide)
    assert targets[0] == "title"
    assert "scenario" in targets
    assert [t for t in targets if t.startswith("point-")] == [
        f"point-{i}" for i in range(POINT_CAPS["intro"])
    ]


def test_code_page_with_steps_hides_point_targets():
    slide = Slide.model_validate(
        {
            "layout": "code",
            "title": "代码",
            "explanation": "解释",
            "points": [{"text": "要点一"}, {"text": "要点二"}],
            "steps": [{"text": f"步骤{i}"} for i in range(9)],
            "code": {"language": "python", "content": "print(1)", "output": "1"},
        }
    )
    targets = allowed_targets(slide)
    assert not any(t.startswith("point-") for t in targets)
    assert [t for t in targets if t.startswith("step-")] == [
        f"step-{i}" for i in range(STEP_CAPS["code"])
    ]
    assert "code" in targets and "output" in targets


def test_allowed_targets_for_structured_layouts():
    compare = Slide.model_validate(
        {
            "layout": "compare",
            "title": "对比",
            "compare": {"a_name": "A", "b_name": "B",
                        "rows": [{"aspect": f"维度{i}", "a": "a", "b": "b"} for i in range(9)]},
        }
    )
    assert [t for t in allowed_targets(compare) if t.startswith("row-")] == [
        f"row-{i}" for i in range(ROW_CAP)
    ]

    flow = Slide.model_validate(
        {"layout": "flow", "title": "流程",
         "flow": [{"label": f"步骤{i}", "desc": "描述"} for i in range(9)]}
    )
    assert [t for t in allowed_targets(flow) if t.startswith("step-")] == [
        f"step-{i}" for i in range(FLOW_CAP)
    ]

    mistakes = Slide.model_validate(
        {"layout": "mistakes", "title": "常见错误",
         "mistakes": [{"wrong": f"错{i}", "fix": "对", "why": "原因"} for i in range(9)]}
    )
    assert [t for t in allowed_targets(mistakes) if t.startswith("row-")] == [
        f"row-{i}" for i in range(MISTAKE_CAP)
    ]

    answer = Slide.model_validate(
        {"layout": "answer", "title": "答案",
         "solutions": [{"q": f"题{i}", "a": "答案", "why": "思路"} for i in range(9)]}
    )
    assert [t for t in allowed_targets(answer) if t.startswith("row-")] == [
        f"row-{i}" for i in range(SOLUTION_CAP)
    ]


def test_allowed_targets_only_visible_refs():
    slide = Slide.model_validate(
        {"layout": "bullets", "title": "只有要点的页面", "points": [{"text": "要点一"}]}
    )
    assert allowed_targets(slide) == ["title", "point-0"]


def test_allowed_targets_skips_title_when_missing():
    slide = Slide.model_validate(
        {"layout": "bullets", "title": "", "points": [{"text": "要点一"}]}
    )
    assert allowed_targets(slide) == ["point-0"]


def test_check_deck_flags_missing_title():
    deck = _deck(
        [
            {"layout": "cover", "title": "封面", "tagline": "一句话"},
            {"layout": "bullets", "title": "", "explanation": "解释说明" * 10,
             "points": [{"text": "要点一"}, {"text": "要点二"}]},
            {"layout": "summary", "title": "总结", "points": [{"text": "小结"}]},
        ]
    )
    issues = check_deck(deck)
    assert any("缺少页面标题" in x for x in issues), issues


def test_merge_outline_titles_fills_empty_titles():
    deck = _deck(
        [
            {"layout": "cover", "title": "封面", "tagline": "一句话"},
            {"layout": "concept", "title": "", "explanation": "解释" * 20,
             "example": "例子" * 20, "points": [{"text": "要点一"}]},
            {"layout": "summary", "title": "总结", "points": [{"text": "小结"}]},
        ]
    )
    outline = Outline.model_validate(
        {
            "title": "测试课件",
            "slides": [
                {"title": "封面标题", "layout": "cover"},
                {"title": "字符串与引号", "layout": "concept"},
                {"title": "总结标题", "layout": "summary"},
                {"title": "填充4", "layout": "bullets"},
                {"title": "填充5", "layout": "bullets"},
                {"title": "填充6", "layout": "bullets"},
            ],
        }
    )
    merge_outline_titles(deck, outline)
    assert deck.slides[1].title == "字符串与引号"
    # 已有标题的页面不被覆盖
    assert deck.slides[2].title == "总结"


def test_merge_outline_titles_skips_when_page_count_differs():
    deck = _deck([{"layout": "cover", "title": "封面", "tagline": "一句话"}])
    outline = Outline.model_validate(
        {
            "title": "测试课件",
            "slides": [{"title": f"大纲页{i}", "layout": "bullets"} for i in range(7)],
        }
    )
    merge_outline_titles(deck, outline)
    assert deck.slides[0].title == "封面"


def test_unknown_cover_theme_is_dropped_instead_of_failing():
    """模型偶尔给出枚举外的学科（如 chemistry），只影响封面配色，不能让整份课件失败。"""
    slide = Slide.model_validate({"layout": "cover", "title": "封面", "theme": "chemistry"})
    assert slide.theme is None

    assert Slide.model_validate({"layout": "cover", "title": "封面", "theme": "math"}).theme == "math"
    assert Slide.model_validate({"layout": "cover", "title": "封面"}).theme is None
