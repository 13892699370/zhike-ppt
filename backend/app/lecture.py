"""AI 老师讲稿生成：每段讲稿绑定一个 PPT 元素 ref，用于语音同步高亮。"""

import json
import logging
from typing import Any, Dict, List

from .llm import chat_json
from .schemas import Slide

logger = logging.getLogger("zhike.lecture")

LECTURE_SYSTEM = """你是一名亲切、专业的中小学/入门课程教师，正在课堂上逐页讲解 PPT。
根据给定的一页 PPT 内容，撰写自然连贯的中文口语讲稿，拆分为若干段（segment）。

输出严格 JSON（不要输出其他文字）：
{"segments": [{"text": "这一段的口语讲稿", "target": "元素ref"}]}

可用的 target（必须从该页实际存在的元素中选择）：
- "title"：页面标题
- "subtitle"：副标题（旧版封面页）
- "tagline"：封面一句话核心介绍
- "scenario"：情境导入/案例背景文字
- "example"：具体例子/案例材料
- "explanation"：概念或代码的整体解释文字
- "point-0"、"point-1"…：第 N 条要点（从 0 开始）
- "step-0"、"step-1"…：第 N 条逐行解析或流程步骤（从 0 开始）
- "row-0"、"row-1"…：第 N 行对比/错误/答案解析（从 0 开始）
- "code"：代码区域
- "output"：运行结果区域
- "note"：底部提示/知识小结文字

讲稿要求：
1. 4~9 段，每段 1~3 句口语化句子（40~120 字），像真老师讲课，不要机械朗读 PPT 原文。
2. 教学顺序：先引入知识点 → 解释含义 → 释义重点词 → 举例或分析代码 → 小结本页。
3. 该页每一个要点（point-N）、解析/步骤（step-N）、对照/错误/答案行（row-N）、代码（code）、运行结果（output）、情境（scenario）、例子（example）都必须至少被一段讲稿覆盖，不得遗漏知识点。
4. 讲到代码时逐行分析：解释函数、括号、引号、参数的作用，并说明运行结果为什么是这样。
5. 对专业术语用通俗语言解释，适合零基础学生。
6. 只讲当前页内容，不提前讲后面页面的知识。
7. 第一段通常是开场/引入（target 为 title），最后一段小结（target 可为 title 或最后一个要点）。
8. target 必须是该页真实存在的元素 ref，segments 顺序即讲课顺序。"""


def _fallback_body_refs(slide: Slide) -> List[str]:
    """SlideBody 末尾的默认要点渲染。

    bullets 版式直接走这里；compare / flow / mistakes / answer 在结构化内容为空时
    会 break 出 switch，同样落到这段默认渲染。
    """
    refs = [f"point-{i}" for i in range(min(len(slide.points), 5))]
    if slide.note:
        refs.append("note")
    return refs


def allowed_targets(slide: Slide) -> List[str]:
    """严格镜像 frontend/components/SlideView.tsx 实际渲染出的 data-lecture-ref。

    这是讲解高亮与质检 L1 的唯一真值来源：多报一个 ref，讲稿就会指向页面上
    不存在的元素，高亮框凭空消失；少报一个 ref，合法讲稿会被误判为非法。

    与 limits.py 的显示上限无关：limits 约束的是生成与 PPTX 排版，
    前端切片是独立的一套数字（例如 code 版式没有 steps 时前端渲染 6 条要点，
    而 POINT_CAPS["code"] 只有 3）。这里只认 SlideView 的真实渲染条件。

    逐条对应 SlideView.tsx：
    - Cover：title 无条件渲染（内容回退到 deckTitle）；tagline / subtitle 只渲染一个
    - SlideInner：非封面 title 仅在 slide.title 非空时渲染
    - SlideBody：每个版式的条件元素、切片数量与 break 回退
    """
    if slide.layout == "cover":
        refs = ["title"]
        if slide.tagline:
            refs.append("tagline")
        elif slide.subtitle:
            refs.append("subtitle")
        return refs

    refs: List[str] = ["title"] if slide.title else []

    if slide.layout == "intro":
        if slide.scenario:
            refs.append("scenario")
        refs += [f"point-{i}" for i in range(min(len(slide.points), 3))]
        if slide.note:
            refs.append("note")
        return refs

    if slide.layout == "objectives":
        refs += [f"point-{i}" for i in range(min(len(slide.points), 4))]
        if slide.note:
            refs.append("note")
        return refs

    if slide.layout == "concept":
        if slide.explanation:
            refs.append("explanation")
        if slide.example:
            refs.append("example")
        refs += [f"point-{i}" for i in range(min(len(slide.points), 4))]
        if slide.note:
            refs.append("note")
        return refs

    if slide.layout == "code":
        if slide.explanation:
            refs.append("explanation")
        # items = steps.length ? steps : points；ref 前缀随 items 来源切换
        items = slide.steps if slide.steps else slide.points
        prefix = "step" if slide.steps else "point"
        refs += [f"{prefix}-{i}" for i in range(min(len(items), 6))]
        if slide.code:
            refs.append("code")
            if slide.code.output:
                refs.append("output")
        return refs

    if slide.layout == "result":
        if slide.code:
            refs.append("code")
            if slide.code.output:
                refs.append("output")
        if slide.explanation:
            refs.append("explanation")
        refs += [f"point-{i}" for i in range(min(len(slide.points), 4))]
        return refs

    if slide.layout == "case":
        # scenario 存在时 example 不渲染；example 还要求本页没有代码
        if slide.scenario:
            refs.append("scenario")
        elif slide.example and not slide.code:
            refs.append("example")
        if slide.code:
            refs.append("code")
            if slide.code.output:
                refs.append("output")
        refs += [f"point-{i}" for i in range(min(len(slide.points), 4))]
        if slide.note:
            refs.append("note")
        return refs

    if slide.layout == "compare":
        if slide.compare and slide.compare.rows:
            refs += [f"row-{i}" for i in range(min(len(slide.compare.rows), 5))]
            if slide.note:
                refs.append("note")
            return refs
        return refs + _fallback_body_refs(slide)

    if slide.layout == "flow":
        if slide.flow:
            if slide.explanation:
                refs.append("explanation")
            refs += [f"step-{i}" for i in range(min(len(slide.flow), 5))]
            if slide.note:
                refs.append("note")
            return refs
        return refs + _fallback_body_refs(slide)

    if slide.layout == "mistakes":
        if slide.mistakes:
            refs += [f"row-{i}" for i in range(min(len(slide.mistakes), 4))]
            if slide.note:
                refs.append("note")
            return refs
        return refs + _fallback_body_refs(slide)

    if slide.layout == "answer":
        if slide.solutions:
            refs += [f"row-{i}" for i in range(min(len(slide.solutions), 4))]
            if slide.note:
                refs.append("note")
            return refs
        return refs + _fallback_body_refs(slide)

    if slide.layout == "summary":
        refs += [f"point-{i}" for i in range(min(len(slide.points), 6))]
        return refs

    if slide.layout == "exercise":
        refs += [f"point-{i}" for i in range(min(len(slide.points), 4))]
        if slide.note:
            refs.append("note")
        return refs

    return refs + _fallback_body_refs(slide)


def _fallback_segment(target: str, slide: Slide) -> str:
    if target == "code":
        return "我们一起来看这段代码，注意它的写法：每一部分都有各自的作用，运行后就会得到下面的结果。"
    if target == "output":
        return "看一下运行结果，它和代码是一一对应的，大家可以对照着理解。"
    if target.startswith("point-"):
        i = int(target.split("-")[1])
        if i < len(slide.points):
            return f"这里再强调一个重点：{slide.points[i].text}。请大家记住这一点。"
    if target.startswith("step-"):
        i = int(target.split("-")[1])
        if i < len(slide.steps):
            return f"我们逐步来看：{slide.steps[i].text}"
        if i < len(slide.flow):
            st = slide.flow[i]
            return f"第{i + 1}步是{st.label}：{st.desc}"
    if target.startswith("row-"):
        i = int(target.split("-")[1])
        if slide.compare and i < len(slide.compare.rows):
            r = slide.compare.rows[i]
            return f"从{r.aspect}这个维度对比：{slide.compare.a_name}是{r.a}，而{slide.compare.b_name}是{r.b}。"
        if i < len(slide.mistakes):
            m = slide.mistakes[i]
            return f"注意这个常见错误：{m.wrong}。正确写法是{m.fix}，因为{m.why}"
        if i < len(slide.solutions):
            sol = slide.solutions[i]
            return f"第{i + 1}题的答案是：{sol.a}。思路是{sol.why}"
    if target == "scenario":
        return slide.scenario or "我们先从一个生活场景进入今天的学习。"
    if target == "example":
        return f"举一个具体的例子：{slide.example}"
    if target == "explanation":
        return slide.explanation or "我们先整体理解这一页的内容。"
    if target == "note":
        return f"最后提醒大家：{slide.note}"
    if target == "tagline":
        return slide.tagline or ""
    if target == "subtitle":
        return slide.subtitle or ""
    return f"这一页的主题是{slide.title}，我们围绕它展开学习。"


async def generate_lecture(deck_title: str, audience: str, slide: Slide,
                           prev_title: str, next_title: str) -> List[Dict[str, Any]]:
    refs = allowed_targets(slide)
    if not refs:
        # 页面没有任何可高亮元素时，编造 target 只会让高亮框凭空消失；
        # 这里如实返回空讲稿，由质检 L2 报告该页没有讲稿段落。
        logger.warning("页面《%s》没有任何可高亮元素，不生成讲稿", slide.title)
        return []

    user = (
        f"课程：{deck_title}；教学对象：{audience}。\n"
        f"上一页标题：{prev_title or '无（这是第一页）'}；下一页标题：{next_title or '无（这是最后一页）'}。\n"
        f"当前页内容 JSON：\n{slide.model_dump_json()}\n"
        f"该页可用 target：{json.dumps(refs, ensure_ascii=False)}"
    )
    raw = await chat_json(LECTURE_SYSTEM, user, purpose="lecture")
    segments = raw.get("segments") or []
    allowed = set(refs)
    default_target = refs[0]
    clean: List[Dict[str, Any]] = []
    rejected: List[Any] = []
    for seg in segments[:16]:
        if not isinstance(seg, dict):
            rejected.append(seg)
            continue
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        target = seg.get("target")
        target = target.strip() if isinstance(target, str) else ""
        # 无效 target 一律丢弃，不改写成别的元素：改写会让高亮指向与讲稿内容
        # 无关的元素，比少一段讲稿更容易误导学生。
        if target not in allowed:
            rejected.append(seg.get("target"))
            continue
        clean.append({"text": text[:200], "target": target})
    if rejected:
        logger.warning(
            "页面《%s》丢弃 %d 段无效 target：%s",
            slide.title, len(rejected), json.dumps(rejected, ensure_ascii=False, default=str),
        )
    if not clean:
        clean = [{"text": _fallback_segment(default_target, slide), "target": default_target}]

    covered = {s["target"] for s in clean}
    missing = [ref for ref in refs if ref not in covered and ref != "title"]
    if missing:
        extra = [{"text": _fallback_segment(ref, slide), "target": ref} for ref in missing]
        # 补漏段落插在结尾小结之前，保证讲课仍以小结收尾
        if len(clean) > 1:
            clean = clean[:-1] + extra + clean[-1:]
        else:
            clean = clean + extra
    return clean[:16]