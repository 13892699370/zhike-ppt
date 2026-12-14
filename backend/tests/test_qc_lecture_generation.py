"""讲稿生成 target 校验测试（批次 0.1 · 3.3.D / 10.5）。

全部使用假 chat_json，不调用真实 LLM。
核心约束：无效 target 一律丢弃并记录，不静默改写成其他元素；
补漏只能使用该页真实存在的 target；没有可用 target 时不强行生成。
"""

import asyncio
import logging

import pytest

from app import lecture
from app.schemas import Slide


def _slide(**kw):
    base = {"layout": "bullets", "title": "要点页", "points": [{"text": "要点一"}, {"text": "要点二"}]}
    base.update(kw)
    return Slide.model_validate(base)


def _fake_chat(monkeypatch, payload, calls=None):
    async def fake(system, user, *, purpose="generic", on_call=None):
        if calls is not None:
            calls.append({"purpose": purpose, "user": user})
        return payload

    monkeypatch.setattr(lecture, "chat_json", fake)


def _generate(slide, **kw):
    return asyncio.run(
        lecture.generate_lecture("测试课程", "零基础学生", slide, "上一页", "下一页", **kw)
    )


def test_valid_targets_are_kept(monkeypatch):
    _fake_chat(monkeypatch, {"segments": [
        {"text": "开场", "target": "title"},
        {"text": "讲要点一", "target": "point-0"},
        {"text": "讲要点二", "target": "point-1"},
    ]})
    segments = _generate(_slide())
    assert [s["target"] for s in segments] == ["title", "point-0", "point-1"]


def test_invalid_target_is_dropped_not_rewritten(monkeypatch, caplog):
    _fake_chat(monkeypatch, {"segments": [
        {"text": "讲代码", "target": "code"},
        {"text": "讲标题", "target": "title"},
    ]})
    with caplog.at_level(logging.WARNING, logger="zhike.lecture"):
        segments = _generate(_slide())

    targets = [s["target"] for s in segments]
    assert "code" not in targets
    # 不允许把无效 target 静默改写成别的元素
    assert targets[0] == "title"
    assert any("丢弃" in r.message for r in caplog.records)


def test_target_of_field_the_layout_does_not_render_is_dropped(monkeypatch):
    """intro 版式不渲染 explanation / example / note 之外的字段。"""
    slide = _slide(layout="intro", title="导入", scenario="情境", points=[{"text": "要点"}])
    _fake_chat(monkeypatch, {"segments": [
        {"text": "讲解释", "target": "explanation"},
        {"text": "讲情境", "target": "scenario"},
    ]})
    segments = _generate(slide)

    assert [s["target"] for s in segments] == ["scenario", "point-0"]


def test_nonexistent_index_target_is_dropped(monkeypatch):
    _fake_chat(monkeypatch, {"segments": [{"text": "讲第九条", "target": "point-99"}]})
    segments = _generate(_slide())
    assert all(s["target"] != "point-99" for s in segments)
    assert {s["target"] for s in segments} <= {"title", "point-0", "point-1"}


def test_duplicate_targets_do_not_create_extra_segments(monkeypatch):
    _fake_chat(monkeypatch, {"segments": [
        {"text": "第一次讲标题", "target": "title"},
        {"text": "第二次讲标题", "target": "title"},
    ]})
    segments = _generate(_slide())
    targets = [s["target"] for s in segments]
    assert targets.count("title") == 2
    # 补漏只补没被覆盖的 target，不会因为重复而重复补
    assert sorted(targets) == sorted(["title", "title", "point-0", "point-1"])


def test_empty_page_without_any_target_returns_no_lecture(monkeypatch):
    """页面没有任何可高亮元素时不得强行生成讲稿，也不应调用 LLM。"""
    calls = []
    _fake_chat(monkeypatch, {"segments": [{"text": "讲标题", "target": "title"}]}, calls=calls)
    slide = Slide.model_validate({"layout": "bullets", "title": ""})

    segments = _generate(slide)

    assert segments == []
    assert calls == []


def test_empty_structured_page_falls_back_to_rendered_points(monkeypatch):
    """compare 结构化内容为空时前端回退渲染 points，补漏必须用这些真实 target。"""
    slide = _slide(layout="compare", title="对比", points=[{"text": "要点一"}, {"text": "要点二"}])
    _fake_chat(monkeypatch, {"segments": [{"text": "开场", "target": "title"}]})
    segments = _generate(slide)

    assert [s["target"] for s in segments] == ["title", "point-0", "point-1"]


def test_missing_targets_are_filled_before_the_closing_segment(monkeypatch):
    slide = _slide(points=[{"text": "要点一"}, {"text": "要点二"}, {"text": "要点三"}])
    _fake_chat(monkeypatch, {"segments": [
        {"text": "开场", "target": "title"},
        {"text": "本页小结", "target": "title"},
    ]})
    segments = _generate(slide)

    assert [s["target"] for s in segments] == ["title", "point-0", "point-1", "point-2", "title"]


def test_non_dict_and_empty_segments_are_dropped(monkeypatch):
    _fake_chat(monkeypatch, {"segments": [
        "纯字符串",
        {"text": "  ", "target": "title"},
        {"text": "有效段落", "target": "title"},
    ]})
    segments = _generate(_slide())
    assert all(isinstance(s, dict) and s["text"].strip() for s in segments)


def test_llm_returning_no_segments_falls_back_to_real_target(monkeypatch):
    _fake_chat(monkeypatch, {"segments": []})
    slide = _slide()
    segments = _generate(slide)

    assert segments
    assert segments[0]["target"] == "title"
    assert {s["target"] for s in segments} <= set(lecture.allowed_targets(slide))
    # 补漏把该页真实存在的 target 都补齐
    assert {s["target"] for s in segments} == set(lecture.allowed_targets(slide))


def test_generated_segments_never_reference_targets_outside_allowed_set(monkeypatch):
    """无论 LLM 返回什么，最终讲稿的 target 必须全部来自该页真实元素。"""
    slide = _slide(layout="code", title="代码", code={"language": "python", "content": "print(1)", "output": "1"},
                   steps=[{"text": "解析一"}, {"text": "解析二"}])
    _fake_chat(monkeypatch, {"segments": [
        {"text": "讲代码", "target": "code"},
        {"text": "讲要点", "target": "point-0"},
        {"text": "讲输出", "target": "output"},
        {"text": "讲不存在的", "target": "note"},
        {"text": "讲步骤", "target": "step-0"},
    ]})
    segments = _generate(slide)

    allowed = set(lecture.allowed_targets(slide))
    assert {s["target"] for s in segments} <= allowed
    assert "point-0" not in {s["target"] for s in segments}  # code 页有 steps 时不渲染 point
    assert "note" not in {s["target"] for s in segments}
