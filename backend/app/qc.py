"""课件质量质检：规则检查 + 一次 LLM 修复，保证生成内容是真实教学材料。"""

import logging
from typing import List

from .limits import (
    CODE_LINE_CAPS, FLOW_CAP, MISTAKE_CAP, POINT_CAPS, ROW_CAP, SOLUTION_CAP, STEP_CAPS,
)
from .llm import LLMError, chat_json
from .prompts import REPAIR_SYSTEM
from .schemas import TEXT_LIMITS, DeckContent, Outline, Slide

logger = logging.getLogger("zhike.qc")

TRUNCATED = "…"


def _substance(s: Slide) -> int:
    n = 0
    if s.explanation and len(s.explanation.strip()) >= 20:
        n += 1
    if s.scenario and len(s.scenario.strip()) >= 30:
        n += 1
    if s.example and len(s.example.strip()) >= 20:
        n += 1
    n += sum(1 for p in s.points if len(p.text.strip()) >= 15)
    n += sum(1 for p in s.steps if len(p.text.strip()) >= 15)
    n += len(s.flow) + len(s.mistakes) + len(s.solutions)
    if s.compare and s.compare.rows:
        n += len(s.compare.rows)
    if s.code and s.code.content.strip():
        n += 2
    return n


def check_deck(deck: DeckContent) -> List[str]:
    issues: List[str] = []
    seen_exp: dict = {}
    seen_points: dict = {}
    for i, s in enumerate(deck.slides):
        tag = f"第{i + 1}页《{s.title}》"
        if s.layout == "cover":
            if not s.tagline:
                issues.append(f"{tag}：封面缺少 tagline 一句话核心介绍")
            if not (s.title or deck.title):
                issues.append(f"{tag}：封面缺少标题")
            continue
        if _substance(s) < 2:
            issues.append(f"{tag}：内容空洞，只有标题或要点过少，需补写解释/例子/解析等真实教学内容")
        if not s.title.strip():
            issues.append(f"第{i + 1}页：缺少页面标题 title，需补一个不超过 20 字的具体标题")
        if s.layout in ("code", "result", "case") and s.code:
            if not s.code.output:
                issues.append(f"{tag}：代码缺少运行结果 output")
        if s.layout == "code" and len(s.steps) < 3:
            issues.append(f"{tag}：缺少逐行解析 steps（至少3条）")
        if s.layout == "concept" and not s.example:
            issues.append(f"{tag}：概念页缺少具体例子 example")
        if s.layout == "answer" and len(s.solutions) < 1:
            issues.append(f"{tag}：答案解析页缺少 solutions")
        if s.layout == "compare" and not (s.compare and s.compare.rows):
            issues.append(f"{tag}：对比页缺少 compare.rows 对照表内容")
        if s.layout == "flow" and not s.flow:
            issues.append(f"{tag}：流程页缺少 flow 步骤")
        if s.layout == "mistakes" and not s.mistakes:
            issues.append(f"{tag}：常见错误页缺少 mistakes 内容")
        if s.layout == "bullets" and not s.points:
            issues.append(f"{tag}：要点页缺少 points 内容")

        for field, limit in TEXT_LIMITS.items():
            value = getattr(s, field, None)
            if isinstance(value, str) and value.endswith(TRUNCATED):
                issues.append(f"{tag}：{field} 超过 {limit} 字被截断，请改写为不超过 {limit} 字的完整内容")

        cap = POINT_CAPS.get(s.layout, 5)
        if cap and len(s.points) > cap:
            issues.append(f"{tag}：要点 {len(s.points)} 条，超过该版式可显示的 {cap} 条，请合并精简")
        if s.code and s.layout in CODE_LINE_CAPS:
            lines = len(s.code.content.split("\n"))
            if lines > CODE_LINE_CAPS[s.layout]:
                issues.append(f"{tag}：代码 {lines} 行，超过该版式可显示的 {CODE_LINE_CAPS[s.layout]} 行，请精简")

        exp = (s.explanation or "").strip()
        if exp:
            if exp in seen_exp:
                issues.append(f"{tag}：explanation 与第{seen_exp[exp] + 1}页重复")
            else:
                seen_exp[exp] = i
        pts = "|".join(p.text.strip() for p in s.points)
        if pts and len(s.points) >= 2:
            if pts in seen_points:
                issues.append(f"{tag}：要点与第{seen_points[pts] + 1}页完全重复")
            else:
                seen_points[pts] = i

    layouts = [s.layout for s in deck.slides]
    if "exercise" not in layouts:
        issues.append("整份课件缺少课堂练习页（exercise）")
    if "answer" not in layouts:
        issues.append("整份课件缺少答案解析页（answer）")
    for i, ly in enumerate(layouts):
        if ly == "exercise" and (i + 1 >= len(layouts) or layouts[i + 1] != "answer"):
            issues.append(f"第{i + 1}页练习后未紧跟答案解析页")
        if ly == "exercise" and i + 1 < len(layouts) and layouts[i + 1] == "answer":
            nq, na = len(deck.slides[i].points), len(deck.slides[i + 1].solutions)
            if nq and na and nq != na:
                issues.append(f"第{i + 1}页练习 {nq} 题，但第{i + 2}页答案只有 {na} 题，需逐题对应")
    if layouts[-1] != "summary":
        issues.append("最后一页不是课程总结（summary）")
    if not any(ly in ("code", "case", "concept") for ly in layouts):
        issues.append("整份课件缺少概念讲解或实例演示页")
    return issues


def merge_outline_titles(deck: DeckContent, outline: Outline) -> DeckContent:
    """内容生成偶尔会漏掉每页 title，用大纲标题补齐，保证预览与 PPTX 都有页面标题。"""
    if len(deck.slides) != len(outline.slides):
        return deck
    for slide, plan in zip(deck.slides, outline.slides):
        if not slide.title.strip() and plan.title.strip():
            slide.title = plan.title.strip()[:60]
    return deck


def normalize_deck(deck: DeckContent) -> DeckContent:
    """把每页条目裁剪到版式可显示上限，保证预览、PPTX、讲解目标三处一致。"""
    for s in deck.slides:
        cap = POINT_CAPS.get(s.layout, 5)
        if cap:
            s.points = s.points[:cap]
        step_cap = STEP_CAPS.get(s.layout)
        if step_cap:
            s.steps = s.steps[:step_cap]
        s.flow = s.flow[:FLOW_CAP]
        if s.compare:
            s.compare.rows = s.compare.rows[:ROW_CAP]
        s.mistakes = s.mistakes[:MISTAKE_CAP]
        s.solutions = s.solutions[:SOLUTION_CAP]
        line_cap = CODE_LINE_CAPS.get(s.layout)
        if s.code and line_cap:
            s.code.content = "\n".join(s.code.content.split("\n")[:line_cap])
    return deck


async def quality_control(deck: DeckContent, on_call=None) -> DeckContent:
    issues = check_deck(deck)
    if not issues:
        return normalize_deck(deck)
    logger.warning("质检发现 %d 个问题：%s", len(issues), " | ".join(issues[:8]))
    user = (
        "质检问题列表：\n" + "\n".join(f"- {x}" for x in issues) +
        "\n\n待修复课件 JSON：\n" + deck.model_dump_json()
    )
    try:
        raw = await chat_json(REPAIR_SYSTEM, user, purpose="repair", on_call=on_call)
        fixed = DeckContent.model_validate(raw)
    except (LLMError, ValueError):
        return normalize_deck(deck)
    # 修复结果必须保留原有页数，且问题数不能变多，否则宁可保留原稿
    if not fixed.slides or fixed.slides[0].layout != "cover":
        return normalize_deck(deck)
    if len(fixed.slides) < len(deck.slides):
        return normalize_deck(deck)
    if len(check_deck(fixed)) >= len(issues):
        return normalize_deck(deck)
    return normalize_deck(fixed)
