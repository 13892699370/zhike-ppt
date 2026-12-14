"""排版器测试：覆盖全部 14 种版式、文本截断与页面完整性。

只测试渲染管线，不涉及 AI，也不会产生线上数据。
"""

from pathlib import Path

import pytest
from pptx import Presentation

from app.ppt_builder import build_deck
from app.schemas import DeckContent, Slide


def _slide(layout: str, **kwargs) -> dict:
    base = {"layout": layout, "title": f"{layout} 页标题"}
    base.update(kwargs)
    return base


def _all_layout_slides() -> list:
    return [
        _slide(
            "cover",
            title="Python print() 入门",
            tagline="让计算机开口说话",
            en_title="YOUR FIRST PYTHON STATEMENT",
            category="编程入门",
            level="零基础",
            theme="code",
        ),
        _slide(
            "intro",
            scenario="上课铃响了，老师想在屏幕上打出一句问候语，同学都能看到。",
            points=[{"text": "print() 能把内容显示在屏幕上", "highlight": True},
                    {"text": "文字要放在引号里"},
                    {"text": "括号不能省略"}],
        ),
        _slide(
            "objectives",
            points=[{"text": "理解 print() 的作用", "highlight": True},
                    {"text": "掌握基本语法格式"},
                    {"text": "能输出字符串与数字"},
                    {"text": "认识常见书写错误"}],
        ),
        _slide(
            "concept",
            explanation="print 是 Python 内置的输出函数，把括号里的内容显示到屏幕上。",
            example="print(\"你好\") 会在屏幕上显示 你好",
            points=[{"text": "函数像一台小机器", "highlight": True},
                    {"text": "参数就是原料"}],
        ),
        _slide(
            "bullets",
            points=[{"text": "要点一：内容要具体", "highlight": True},
                    {"text": "要点二：避免空话"},
                    {"text": "要点三：每条不超过一行"}],
            note="提示：课堂上可让学生先自己读一遍。",
        ),
        _slide(
            "code",
            explanation="第一行代码把文字显示到屏幕，注意引号和括号都要成对出现。",
            code={"language": "python", "content": "print(\"Hello World\")", "output": "Hello World"},
            steps=[{"text": "print 是函数名"}, {"text": "括号里是参数"},
                   {"text": "引号包住文字"}, {"text": "运行后输出结果"}],
        ),
        _slide(
            "result",
            explanation="把上一段代码跑一遍，看看屏幕上的输出。",
            code={"language": "python", "content": "print(2026)", "output": "2026"},
            points=[{"text": "输出与代码一一对应", "highlight": True},
                    {"text": "数字不需要引号"}],
        ),
        _slide(
            "case",
            scenario="小明想在生日贺卡程序里打印祝福语。",
            code={"language": "python", "content": "print(\"生日快乐\")", "output": "生日快乐"},
            points=[{"text": "先写函数名再写括号", "highlight": True},
                    {"text": "引号内的内容原样输出"}],
        ),
        _slide(
            "compare",
            compare={
                "a_name": "字符串",
                "b_name": "数字",
                "rows": [
                    {"aspect": "写法", "a": "需要引号", "b": "直接写"},
                    {"aspect": "输出", "a": "原样输出", "b": "原样输出"},
                    {"aspect": "常见错误", "a": "忘记引号", "b": "多余引号"},
                ],
            },
        ),
        _slide(
            "flow",
            flow=[{"label": "写代码", "desc": "在编辑器里输入语句"},
                  {"label": "保存", "desc": "保存为 .py 文件"},
                  {"label": "运行", "desc": "在终端执行 python 文件"},
                  {"label": "看结果", "desc": "屏幕显示输出"}],
        ),
        _slide(
            "mistakes",
            mistakes=[
                {"wrong": "print(Hello)", "fix": "print(\"Hello\")", "why": "没有引号会被当成变量名"},
                {"wrong": "print \"Hello\"", "fix": "print(\"Hello\")", "why": "Python 3 必须使用括号"},
            ],
        ),
        _slide(
            "exercise",
            points=[{"text": "用 print() 输出自己的名字"},
                    {"text": "同时输出名字和年龄"},
                    {"text": "故意去掉引号，观察报错"}],
            note="遇到报错不要慌，读最后一行的提示。",
        ),
        _slide(
            "answer",
            solutions=[
                {"q": "输出名字", "a": "print(\"小明\")", "why": "文字要放在引号里"},
                {"q": "输出名字和年龄", "a": "print(\"小明\", 18)", "why": "逗号分隔多个内容"},
                {"q": "去掉引号会怎样", "a": "报 NameError", "why": "没有引号会被当成变量名"},
            ],
        ),
        _slide(
            "summary",
            points=[{"text": "print() 把内容输出到屏幕", "highlight": True},
                    {"text": "文字加引号，数字不用"},
                    {"text": "逗号分隔多个内容"},
                    {"text": "括号引号必须成对"}],
        ),
    ]


@pytest.fixture()
def full_deck() -> DeckContent:
    return DeckContent.model_validate(
        {
            "title": "Python print() 入门",
            "subtitle": "零基础学生的第一堂编程课",
            "audience": "零基础学生",
            "slides": _all_layout_slides(),
        }
    )


def _texts(prs: Presentation) -> list:
    out = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                out.append(shape.text_frame.text)
    return out


def test_all_layouts_render(full_deck: DeckContent, tmp_path: Path):
    out = tmp_path / "all_layouts.pptx"
    build_deck(full_deck, out)
    prs = Presentation(str(out))
    assert len(prs.slides) == len(full_deck.slides) == 14
    assert prs.slide_width > prs.slide_height
    for i, slide in enumerate(prs.slides):
        assert len(slide.shapes) > 0, f"第{i + 1}页为空"


def test_every_layout_has_visible_title(full_deck: DeckContent, tmp_path: Path):
    out = tmp_path / "titles.pptx"
    build_deck(full_deck, out)
    prs = Presentation(str(out))
    texts = _texts(prs)
    for slide in full_deck.slides:
        assert any(slide.title in t for t in texts), f"{slide.layout} 页标题没有出现在 PPTX 中"


def test_long_text_is_clipped_not_overflowed(tmp_path: Path):
    long_text = "这" * 400
    deck = DeckContent.model_validate(
        {
            "title": "截断测试",
            "audience": "零基础学生",
            "slides": _all_layout_slides()[:6]
            + [
                _slide("bullets", title="超长文本页", explanation=long_text,
                       points=[{"text": "要点一"}, {"text": "要点二"}]),
                _slide("summary", points=[{"text": "小结一"}, {"text": "小结二"}]),
            ],
        }
    )
    slide = deck.slides[6]
    assert len(slide.explanation) <= 170
    assert slide.explanation.endswith("…")

    out = tmp_path / "clipped.pptx"
    build_deck(deck, out)
    prs = Presentation(str(out))
    for text in _texts(prs):
        assert len(text) < 400, "PPTX 中出现了未截断的超长文本"


def test_code_lines_are_capped():
    code = "\n".join(f"print({i})" for i in range(40))
    deck = DeckContent.model_validate(
        {
            "title": "代码行数测试",
            "audience": "零基础学生",
            "slides": _all_layout_slides()[:6]
            + [
                _slide("code", title="超长代码", code={"language": "python", "content": code, "output": "0"},
                       steps=[{"text": "步骤一"}, {"text": "步骤二"}, {"text": "步骤三"}]),
                _slide("summary", points=[{"text": "小结一"}, {"text": "小结二"}]),
            ],
        }
    )
    assert len(deck.slides[6].code.content.split("\n")) == 14
