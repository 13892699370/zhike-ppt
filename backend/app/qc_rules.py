"""结构化规则引擎（第三阶段第二批 · 批次 0）。

只做确定性检查：把 qc.check_deck 的 23 个判定点升级为结构化 Issue，
并新增讲解缓存 target 合法性检查。本模块不调用 LLM、不写数据库、不修改课件。

与 qc.check_deck 的关系：
- qc.check_deck 保持原样，生成链路继续使用它，行为零变化；
- 本模块独立实现同一套判定条件（不解析中文字符串），
  由 tests/test_qc_structured.py 证明两者触发结果一致。
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .lecture import allowed_targets
from .limits import CODE_LINE_CAPS, POINT_CAPS
from .qc import TRUNCATED, _substance
from .qc_models import (
    RULE_VERSION, SEVERITY_ORDER, UNIMPLEMENTED_DIMENSIONS,
    IssueEvidence, QCIssue,
)
from .schemas import CODE_MAX_LINES, TEXT_LIMITS, DeckContent, Slide


@dataclass(frozen=True)
class RuleSpec:
    check: str
    dimension: str
    rule_id: str
    severity: str
    fix_level: str
    name: str


# 检查编号一经确定不再随规则顺序调整而变化；新增规则只能追加新编号。
RULE_SPECS: Dict[str, RuleSpec] = {
    spec.check: spec for spec in [
        RuleSpec("P1", "page", "qc.rule.cover_missing_tagline", "minor", "confirm", "封面缺少 tagline"),
        RuleSpec("P2", "page", "qc.rule.cover_missing_title", "major", "confirm", "封面缺少标题"),
        RuleSpec("P3", "page", "qc.rule.text_truncated", "minor", "confirm", "文本超长被截断"),
        RuleSpec("P4", "page", "qc.rule.missing_slide_title", "major", "confirm", "正文页缺少标题"),
        RuleSpec("P5", "page", "qc.rule.points_exceed_cap", "minor", "confirm", "要点条数超过版式上限"),
        RuleSpec("P6", "page", "qc.rule.code_lines_exceed_cap", "minor", "confirm", "代码行数超过版式上限"),
        RuleSpec("C1", "content", "qc.rule.empty_content", "major", "confirm", "页面内容空洞"),
        RuleSpec("C2", "content", "qc.rule.code_missing_steps", "major", "confirm", "代码页缺少逐行解析"),
        RuleSpec("C3", "content", "qc.rule.concept_missing_example", "major", "confirm", "概念页缺少例子"),
        RuleSpec("C4", "content", "qc.rule.answer_missing_solutions", "major", "confirm", "答案页缺少解析"),
        RuleSpec("C5", "content", "qc.rule.compare_missing_rows", "major", "confirm", "对比页缺少对照表"),
        RuleSpec("C6", "content", "qc.rule.flow_missing_steps", "major", "confirm", "流程页缺少步骤"),
        RuleSpec("C7", "content", "qc.rule.mistakes_missing_items", "major", "confirm", "常见错误页缺少内容"),
        RuleSpec("C8", "content", "qc.rule.bullets_missing_points", "major", "confirm", "要点页缺少要点"),
        RuleSpec("C9", "content", "qc.rule.duplicate_explanation", "minor", "confirm", "解释与其他页重复"),
        RuleSpec("C10", "content", "qc.rule.duplicate_points", "minor", "confirm", "要点与其他页完全重复"),
        RuleSpec("D1", "code", "qc.rule.code_missing_output", "major", "confirm", "代码缺少运行结果"),
        RuleSpec("S1", "structure", "qc.rule.missing_exercise_page", "major", "confirm", "整份缺少练习页"),
        RuleSpec("S2", "structure", "qc.rule.missing_answer_page", "major", "confirm", "整份缺少答案页"),
        RuleSpec("S3", "structure", "qc.rule.exercise_not_followed_by_answer", "major", "confirm", "练习后未紧跟答案"),
        RuleSpec("S4", "structure", "qc.rule.question_answer_count_mismatch", "major", "confirm", "题数与答案数不一致"),
        RuleSpec("S5", "structure", "qc.rule.last_page_not_summary", "minor", "confirm", "末页不是总结"),
        RuleSpec("S6", "structure", "qc.rule.missing_concept_or_case_page", "major", "confirm", "整份缺少概念或实例页"),
        RuleSpec("L1", "lecture", "qc.rule.lecture_invalid_target", "major", "confirm", "讲解 target 不存在"),
        RuleSpec("L2", "lecture", "qc.rule.lecture_cache_unusable", "major", "confirm", "讲解缓存不可用"),
    ]
}

IMPLEMENTED_CHECKS: List[str] = list(RULE_SPECS)

# 只有这些字段在 SlideView 上有 data-lecture-ref；其余字段不给 ref，避免高亮落空。
# tagline / subtitle 只在封面页存在，而 P3 永不在封面页触发，
# 因此这两项的 ref_present 恒为 False；保留是为了不改变已有报告的字段形状。
FIELD_REFS = {
    "explanation": "explanation",
    "scenario": "scenario",
    "example": "example",
    "note": "note",
    "tagline": "tagline",
    "subtitle": "subtitle",
}


class _Builder:
    """按检查编号顺序发号，保证同一次报告内 issue_id 唯一且可复现。"""

    def __init__(self, report_id: str, deck_id: Optional[str]):
        self.report_id = report_id
        self.deck_id = deck_id
        self.issues: List[QCIssue] = []
        self._seq: Dict[str, int] = {}

    def add(
        self,
        check: str,
        *,
        page_index: Optional[int] = None,
        ref: Optional[str] = None,
        ref_present: Optional[bool] = None,
        what: str,
        evidence: IssueEvidence,
        why: str,
        suggestion: str,
        severity: Optional[str] = None,
    ) -> None:
        spec = RULE_SPECS[check]
        n = self._seq.get(check, 0) + 1
        self._seq[check] = n
        self.issues.append(
            QCIssue(
                issue_id=f"{check}-{n:03d}",
                report_id=self.report_id,
                deck_id=self.deck_id,
                dimension=spec.dimension,
                check=check,
                severity=severity or spec.severity,
                status="confirmed",
                source="rule",
                page_index=page_index,
                ref=ref,
                ref_present=ref_present,
                what=what,
                evidence=evidence,
                why=why,
                suggestion=suggestion,
                fix_level=spec.fix_level,
                confidence=1.0,
                rule_id=spec.rule_id,
                rule_version=RULE_VERSION,
            )
        )


def _page_tag(i: int, slide: Slide) -> str:
    return f"第{i + 1}页《{slide.title}》"


def _ref_present(refs: set, ref: Optional[str]) -> Optional[bool]:
    if ref is None:
        return None
    return ref in refs


@dataclass
class DeckCheckOutcome:
    """规则检查结果：问题列表 + 无法完成验证的适用对象计数。"""

    issues: List[QCIssue]
    # 检查编号 -> 存在适用对象但无法完成有效验证的数量
    unverified: Dict[str, int]
    # 检查编号 -> 无法验证的原因（写进报告，供排查）
    unverified_reasons: Dict[str, str]


def run_deck_check(
    deck: DeckContent, report_id: str = "", deck_id: Optional[str] = None
) -> DeckCheckOutcome:
    """对课件执行 23 条确定性规则，返回结构化 Issue 与无法验证的计数。

    判定条件与 qc.check_deck 完全一致，输出结构不同。
    """
    unverified: Dict[str, int] = {}
    unverified_reasons: Dict[str, str] = {}
    if not deck.slides:
        return DeckCheckOutcome([], unverified, unverified_reasons)

    b = _Builder(report_id, deck_id)
    seen_exp: Dict[str, int] = {}
    seen_points: Dict[str, int] = {}

    for i, s in enumerate(deck.slides):
        tag = _page_tag(i, s)
        refs = set(allowed_targets(s))

        if s.layout == "cover":
            if not s.tagline:
                b.add(
                    "P1", page_index=i, ref="tagline", ref_present=_ref_present(refs, "tagline"),
                    what=f"第{i + 1}页封面缺少 tagline 一句话核心介绍",
                    evidence=IssueEvidence(
                        type="missing_field", field=f"slides[{i}].tagline",
                        actual_value=s.tagline or "", expected="非空 tagline",
                    ),
                    why="封面是课件的第一印象，缺少一句话介绍时投影封面显得空洞，也无法快速说明本课主题",
                    suggestion="根据本课主题补一句不超过 60 字的核心介绍",
                )
            if not (s.title or deck.title):
                b.add(
                    "P2", page_index=i, ref="title", ref_present=_ref_present(refs, "title"),
                    what=f"第{i + 1}页封面缺少标题（页面标题与课件标题均为空）",
                    evidence=IssueEvidence(
                        type="missing_field", field=f"slides[{i}].title",
                        actual_value=s.title, expected="非空标题（slides[i].title 或 deck.title）",
                    ),
                    why="封面没有标题时预览与 PPTX 都无法显示课程名称，下载文件名只能回退到默认名",
                    suggestion="补充课程标题，页面标题或课件标题任一非空即可",
                )
            continue

        if _substance(s) < 2:
            b.add(
                "C1", page_index=i,
                what=f"{tag}：内容空洞，只有标题或要点过少",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}]",
                    actual_value="有效内容项不足 2 项",
                    expected="至少 2 项有效内容（解释/情境/例子/要点/步骤/流程/错误/答案/对照/代码）",
                ),
                why="该页几乎没有可讲解的教学内容，预览与投影都会接近空白页",
                suggestion="补写解释、例子或解析等真实教学内容",
            )

        if not s.title.strip():
            b.add(
                "P4", page_index=i, ref="title", ref_present=_ref_present(refs, "title"),
                what=f"第{i + 1}页缺少页面标题",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].title",
                    actual_value=s.title, expected="非空页面标题",
                ),
                why="页面缺少标题会影响教学内容识别和讲解定位",
                suggestion="根据本页教学内容补充简洁明确的标题（不超过 20 字）",
            )

        if s.layout in ("code", "result", "case") and s.code:
            if not s.code.output:
                b.add(
                    "D1", page_index=i, ref="output", ref_present=_ref_present(refs, "output"),
                    what=f"{tag}：代码缺少运行结果 output",
                    evidence=IssueEvidence(
                        type="missing_field", field=f"slides[{i}].code.output",
                        actual_value=s.code.output or "", expected="非空运行结果",
                    ),
                    why="没有运行结果时学生看不到代码的实际效果，也无法对照理解",
                    suggestion="补上这段代码的真实运行结果",
                )

        if s.layout == "code" and len(s.steps) < 3:
            b.add(
                "C2", page_index=i, ref="step-0", ref_present=_ref_present(refs, "step-0"),
                what=f"{tag}：缺少逐行解析 steps（当前 {len(s.steps)} 条，至少 3 条）",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].steps",
                    actual_value=f"{len(s.steps)} 条", expected="至少 3 条逐行解析",
                ),
                why="代码页没有逐行解析时，学生无法理解每一行代码的作用",
                suggestion="补齐至少 3 条逐行解析，说明关键语句的含义",
            )

        if s.layout == "concept" and not s.example:
            b.add(
                "C3", page_index=i, ref="example", ref_present=_ref_present(refs, "example"),
                what=f"{tag}：概念页缺少具体例子 example",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].example",
                    actual_value=s.example or "", expected="非空具体例子",
                ),
                why="概念页只有定义没有例子时，零基础学生难以把抽象概念和实际对应起来",
                suggestion="补一个具体例子说明这个概念",
            )

        if s.layout == "answer" and len(s.solutions) < 1:
            b.add(
                "C4", page_index=i, ref="row-0", ref_present=_ref_present(refs, "row-0"),
                what=f"{tag}：答案解析页缺少 solutions",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].solutions",
                    actual_value=f"{len(s.solutions)} 条", expected="至少 1 条答案解析",
                ),
                why="练习页没有对应解析时，学生无法自查对错",
                suggestion="补上与练习题逐题对应的答案与思路",
            )

        if s.layout == "compare" and not (s.compare and s.compare.rows):
            b.add(
                "C5", page_index=i, ref="row-0", ref_present=_ref_present(refs, "row-0"),
                what=f"{tag}：对比页缺少 compare.rows 对照表内容",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].compare.rows",
                    actual_value="0 行", expected="至少 1 行对照",
                ),
                why="对比页没有对照表时，页面只剩标题，辨析内容全部丢失",
                suggestion="补上至少 1 行对照内容",
            )

        if s.layout == "flow" and not s.flow:
            b.add(
                "C6", page_index=i, ref="step-0", ref_present=_ref_present(refs, "step-0"),
                what=f"{tag}：流程页缺少 flow 步骤",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].flow",
                    actual_value="0 步", expected="至少 1 个流程步骤",
                ),
                why="流程页没有步骤时，页面只剩标题，过程性知识无法呈现",
                suggestion="补上流程步骤",
            )

        if s.layout == "mistakes" and not s.mistakes:
            b.add(
                "C7", page_index=i, ref="row-0", ref_present=_ref_present(refs, "row-0"),
                what=f"{tag}：常见错误页缺少 mistakes 内容",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].mistakes",
                    actual_value="0 条", expected="至少 1 条常见错误",
                ),
                why="常见错误页没有内容时，学生无法提前规避典型错误",
                suggestion="补上至少 1 条常见错误及正确写法",
            )

        if s.layout == "bullets" and not s.points:
            b.add(
                "C8", page_index=i, ref="point-0", ref_present=_ref_present(refs, "point-0"),
                what=f"{tag}：要点页缺少 points 内容",
                evidence=IssueEvidence(
                    type="missing_field", field=f"slides[{i}].points",
                    actual_value="0 条", expected="至少 1 条要点",
                ),
                why="要点页没有要点时，页面只剩标题，知识点全部丢失",
                suggestion="补上本页要点",
            )

        for field, limit in TEXT_LIMITS.items():
            value = getattr(s, field, None)
            if isinstance(value, str) and value.endswith(TRUNCATED):
                ref = FIELD_REFS.get(field)
                b.add(
                    "P3", page_index=i, ref=ref, ref_present=_ref_present(refs, ref),
                    what=f"{tag}：{field} 超过 {limit} 字被截断",
                    evidence=IssueEvidence(
                        type="limit_exceeded", field=f"slides[{i}].{field}",
                        limit=limit, actual=len(value), actual_value=value,
                        expected=f"不超过 {limit} 字的完整内容（当前以省略号结尾，说明原始内容超长被截断）",
                    ),
                    why="被截断的文本以省略号结尾，学生看到的是不完整的句子",
                    suggestion=f"把 {field} 改写为不超过 {limit} 字的完整内容",
                )

        cap = POINT_CAPS.get(s.layout, 5)
        if cap and len(s.points) > cap:
            hidden_ref = f"point-{cap}"
            b.add(
                "P5", page_index=i, ref=hidden_ref, ref_present=_ref_present(refs, hidden_ref),
                what=f"{tag}：要点 {len(s.points)} 条，超过该版式可显示的 {cap} 条",
                evidence=IssueEvidence(
                    type="limit_exceeded", field=f"slides[{i}].points",
                    limit=cap, actual=len(s.points),
                    expected=f"不超过 {cap} 条（多出的 {len(s.points) - cap} 条不会显示）",
                ),
                why=f"预览与 PPTX 只显示前 {cap} 条要点，多出的内容会被静默隐藏",
                suggestion=f"把要点合并精简到 {cap} 条以内",
            )

        if s.code and s.layout in CODE_LINE_CAPS:
            lines = len(s.code.content.split("\n"))
            line_cap = CODE_LINE_CAPS[s.layout]
            if lines > line_cap:
                b.add(
                    "P6", page_index=i, ref="code", ref_present=_ref_present(refs, "code"),
                    what=f"{tag}：代码 {lines} 行，超过该版式可显示的 {line_cap} 行",
                    evidence=IssueEvidence(
                        type="limit_exceeded", field=f"slides[{i}].code.content",
                        limit=line_cap, actual=lines, expected=f"不超过 {line_cap} 行",
                    ),
                    why=f"代码框只显示前 {line_cap} 行，多出的代码会被静默截断",
                    suggestion=f"把代码精简到 {line_cap} 行以内",
                )
            elif lines >= CODE_MAX_LINES:
                # Slide 校验阶段已把代码裁剪到 CODE_MAX_LINES 行，原始行数不可知。
                # 当版式上限不小于裁剪上限时，"刚好等于上限"既可能是合规也可能是
                # 被裁剪的结果，无法完成有效验证，只能如实记为 unverified。
                unverified["P6"] = unverified.get("P6", 0) + 1
                unverified_reasons["P6"] = (
                    f"代码内容在 Slide 校验阶段已被裁剪到 {CODE_MAX_LINES} 行，"
                    f"原始行数不可知；当版式上限不小于裁剪上限时无法判断原始代码是否超长"
                )

        exp = (s.explanation or "").strip()
        if exp:
            if exp in seen_exp:
                other = seen_exp[exp]
                b.add(
                    "C9", page_index=i, ref="explanation", ref_present=_ref_present(refs, "explanation"),
                    what=f"{tag}：explanation 与第{other + 1}页重复",
                    evidence=IssueEvidence(
                        type="duplicate", field=f"slides[{i}].explanation",
                        quote=exp, other_page_index=other,
                    ),
                    why="两页解释完全相同会让学生误以为重复讲同一个知识点，浪费课时",
                    suggestion="改写本页解释，或与重复页合并",
                )
            else:
                seen_exp[exp] = i

        pts = "|".join(p.text.strip() for p in s.points)
        if pts and len(s.points) >= 2:
            if pts in seen_points:
                other = seen_points[pts]
                b.add(
                    "C10", page_index=i, ref="point-0", ref_present=_ref_present(refs, "point-0"),
                    what=f"{tag}：要点与第{other + 1}页完全重复",
                    evidence=IssueEvidence(
                        type="duplicate", field=f"slides[{i}].points",
                        quote="；".join(p.text.strip() for p in s.points),
                        other_page_index=other,
                    ),
                    why="两页要点完全相同说明有一页没有新增知识点",
                    suggestion="改写本页要点，或与重复页合并",
                )
            else:
                seen_points[pts] = i

    layouts = [s.layout for s in deck.slides]
    if "exercise" not in layouts:
        b.add(
            "S1",
            what="整份课件缺少课堂练习页（exercise）",
            evidence=IssueEvidence(
                type="structural", field="deck.slides",
                actual_value="没有 exercise 页", expected="至少 1 页课堂练习",
            ),
            why="没有练习页时学生无法当场检验是否听懂",
            suggestion="补一页课堂练习",
        )
    if "answer" not in layouts:
        b.add(
            "S2",
            what="整份课件缺少答案解析页（answer）",
            evidence=IssueEvidence(
                type="structural", field="deck.slides",
                actual_value="没有 answer 页", expected="至少 1 页答案解析",
            ),
            why="没有答案解析页时学生无法自查对错",
            suggestion="补一页与练习对应的答案解析",
        )
    for i, ly in enumerate(layouts):
        if ly == "exercise" and (i + 1 >= len(layouts) or layouts[i + 1] != "answer"):
            nxt = layouts[i + 1] if i + 1 < len(layouts) else "无（练习页是末页）"
            b.add(
                "S3", page_index=i,
                what=f"第{i + 1}页练习后未紧跟答案解析页",
                evidence=IssueEvidence(
                    type="structural", field=f"slides[{i}].layout / slides[{i + 1}].layout",
                    actual_value=f"练习页之后是 {nxt}", expected="紧跟 answer 页",
                ),
                why="练习与答案被其他页面隔开时，学生做题后要翻找答案，课堂节奏被打断",
                suggestion="把答案解析页紧跟在练习页之后",
            )
        if ly == "exercise" and i + 1 < len(layouts) and layouts[i + 1] == "answer":
            nq, na = len(deck.slides[i].points), len(deck.slides[i + 1].solutions)
            if nq and na and nq != na:
                b.add(
                    "S4", page_index=i,
                    what=f"第{i + 1}页练习 {nq} 题，但第{i + 2}页答案只有 {na} 题",
                    evidence=IssueEvidence(
                        type="structural",
                        field=f"slides[{i}].points / slides[{i + 1}].solutions",
                        actual_value=f"{nq} 题 / {na} 题", expected="题数与答案数一致",
                    ),
                    why="题数与答案数不对应时，学生无法逐题对照答案",
                    suggestion="补齐或删减答案，使题数与答案数逐题对应",
                )
    if layouts[-1] != "summary":
        b.add(
            "S5", page_index=len(layouts) - 1,
            what="最后一页不是课程总结（summary）",
            evidence=IssueEvidence(
                type="structural", field=f"slides[{len(layouts) - 1}].layout",
                actual_value=layouts[-1], expected="summary",
            ),
            why="没有总结页时课堂缺少收尾，学生难以形成整体印象",
            suggestion="把最后一页改为课程总结",
        )
    if not any(ly in ("code", "case", "concept") for ly in layouts):
        b.add(
            "S6",
            what="整份课件缺少概念讲解或实例演示页",
            evidence=IssueEvidence(
                type="structural", field="deck.slides",
                actual_value="没有 code / case / concept 页",
                expected="至少 1 页概念讲解或实例演示",
            ),
            why="缺少概念讲解或实例演示时，课件只有要点罗列，难以支撑理解",
            suggestion="补一页概念讲解或实例演示",
        )
    return DeckCheckOutcome(b.issues, unverified, unverified_reasons)


def check_deck_structured(
    deck: DeckContent, report_id: str = "", deck_id: Optional[str] = None
) -> List[QCIssue]:
    """只返回问题列表的兼容入口；覆盖率统计请用 run_deck_check。"""
    return run_deck_check(deck, report_id, deck_id).issues


@dataclass
class LectureCheckOutcome:
    """讲解缓存检查结果：问题列表 + 实际检查过的对象数量。"""

    issues: List[QCIssue]
    # 实际评估过的讲解缓存行数（L2 的适用对象数）
    rows_examined: int
    # 实际做过 target 校验的讲稿段落数（L1 的适用对象数）
    segments_checked: int


def run_lecture_check(
    slides: List[Slide],
    lecture_rows: List[Dict[str, Any]],
    report_id: str = "",
    deck_id: Optional[str] = None,
) -> LectureCheckOutcome:
    """只读校验讲解缓存：target 必须属于该页 allowed_targets。

    不修改、不删除、不重新生成任何讲稿；异常缓存如实报告，不静默跳过。
    lecture_rows 的元素来自 db.list_lectures，segments_json 为原始字符串。

    关于 deck_id 不匹配分支：db.list_lectures 用 WHERE deck_id=? 过滤，
    因此经由接口真实链路传入的行不会命中该分支。它是传入数据校验
    （防止未来其他调用方把别的课件的缓存传进来），不是当前 SQL 链路可检测的异常。
    """
    b = _Builder(report_id, deck_id)
    refs_by_page: Dict[int, List[str]] = {}
    rows_examined = 0
    segments_checked = 0

    for row in lecture_rows:
        rows_examined += 1
        row_deck = row.get("deck_id")
        idx = row.get("slide_index")
        raw = row.get("segments_json")

        if deck_id is not None and row_deck != deck_id:
            b.add(
                "L2", page_index=idx if isinstance(idx, int) else None,
                what=f"讲解缓存的 deck_id 与当前课件不一致（缓存属于 {row_deck}）",
                evidence=IssueEvidence(
                    type="structural", field="lectures.deck_id",
                    actual_value=str(row_deck), expected=str(deck_id),
                ),
                why="缓存属于其他课件时，页面与讲稿无法对应",
                suggestion="核对缓存归属；本批只报告不修改",
            )
            continue

        if not isinstance(idx, int) or idx < 0 or idx >= len(slides):
            b.add(
                "L2", page_index=idx if isinstance(idx, int) else None,
                what=f"讲解缓存的页面索引 {idx} 超出课件页数范围（0~{len(slides) - 1}）",
                evidence=IssueEvidence(
                    type="structural", field="lectures.slide_index",
                    actual_value=str(idx), expected=f"0~{len(slides) - 1}",
                ),
                why="缓存指向不存在的页面时，前端无法定位讲稿对应的内容",
                suggestion="核对缓存页码；本批只报告不修改",
            )
            continue

        try:
            segments = json.loads(raw) if isinstance(raw, str) else raw
        except ValueError:
            b.add(
                "L2", page_index=idx,
                what=f"第{idx + 1}页讲解缓存无法解析为 JSON",
                evidence=IssueEvidence(
                    type="structural", field=f"lectures[{idx}].segments_json",
                    actual_value=str(raw)[:120], expected="可解析的 JSON 数组",
                ),
                why="缓存损坏时前端拿不到讲稿，讲解功能会直接失效",
                suggestion="核对缓存内容；本批只报告不修改",
            )
            continue

        if not isinstance(segments, list):
            b.add(
                "L2", page_index=idx,
                what=f"第{idx + 1}页讲解缓存不是数组",
                evidence=IssueEvidence(
                    type="structural", field=f"lectures[{idx}].segments_json",
                    actual_value=type(segments).__name__, expected="JSON 数组",
                ),
                why="缓存结构异常时前端无法渲染讲稿",
                suggestion="核对缓存内容；本批只报告不修改",
            )
            continue

        if not segments:
            b.add(
                "L2", page_index=idx, severity="minor",
                what=f"第{idx + 1}页讲解缓存没有任何讲稿段落",
                evidence=IssueEvidence(
                    type="missing_field", field=f"lectures[{idx}].segments_json",
                    actual_value="[]", expected="至少 1 段讲稿",
                ),
                why="缓存为空时该页没有可播放的讲稿",
                suggestion="重新生成该页讲稿；本批只报告不修改",
            )
            continue

        if idx not in refs_by_page:
            refs_by_page[idx] = allowed_targets(slides[idx])
        allowed = refs_by_page[idx]
        allowed_set = set(allowed)

        for j, seg in enumerate(segments):
            if not isinstance(seg, dict):
                b.add(
                    "L2", page_index=idx,
                    what=f"第{idx + 1}页第{j + 1}段讲稿不是对象",
                    evidence=IssueEvidence(
                        type="structural",
                        field=f"lectures[{idx}].segments[{j}]",
                        actual_value=type(seg).__name__, expected="包含 text 与 target 的对象",
                    ),
                    why="段落结构异常时前端无法渲染该段讲稿",
                    suggestion="核对缓存内容；本批只报告不修改",
                )
                continue

            segments_checked += 1

            if "target" not in seg:
                b.add(
                    "L1", page_index=idx,
                    what=f"第{idx + 1}页第{j + 1}段讲稿缺少 target",
                    evidence=IssueEvidence(
                        type="invalid_target",
                        field=f"lectures[{idx}].segments[{j}].target",
                        actual_value=None, allowed_targets=allowed,
                        segment_index=j, note="target 字段缺失",
                    ),
                    why="缺少 target 时前端找不到高亮元素，讲解时高亮会消失",
                    suggestion="为该段补一个该页真实存在的 target；本批只报告不修改",
                )
                continue

            target = seg.get("target")
            if not isinstance(target, str) or not target.strip():
                b.add(
                    "L1", page_index=idx,
                    what=f"第{idx + 1}页第{j + 1}段讲稿的 target 为空",
                    evidence=IssueEvidence(
                        type="invalid_target",
                        field=f"lectures[{idx}].segments[{j}].target",
                        actual_value="" if target is None else str(target),
                        allowed_targets=allowed,
                        segment_index=j, note="target 为空",
                    ),
                    why="target 为空时前端找不到高亮元素，讲解时高亮会消失",
                    suggestion="为该段补一个该页真实存在的 target；本批只报告不修改",
                )
                continue

            if target not in allowed_set:
                b.add(
                    "L1", page_index=idx,
                    what=f"第{idx + 1}页第{j + 1}段讲稿的 target「{target}」在该页不存在",
                    evidence=IssueEvidence(
                        type="invalid_target",
                        field=f"lectures[{idx}].segments[{j}].target",
                        actual_value=target, allowed_targets=allowed,
                        segment_index=j, note="target 不在 allowed_targets 中",
                    ),
                    why="页面没有该元素时前端找不到高亮目标，讲到这一段时高亮会凭空消失",
                    suggestion="把 target 改为该页真实存在的元素，或重新生成该页讲稿；本批只报告不修改",
                )
    return LectureCheckOutcome(b.issues, rows_examined, segments_checked)


def check_lecture_targets(
    slides: List[Slide],
    lecture_rows: List[Dict[str, Any]],
    report_id: str = "",
    deck_id: Optional[str] = None,
) -> List[QCIssue]:
    """只返回问题列表的兼容入口；覆盖率统计请用 run_lecture_check。"""
    return run_lecture_check(slides, lecture_rows, report_id, deck_id).issues


def deck_content_from_row(row: Dict[str, Any]) -> DeckContent:
    """把数据库行还原成 DeckContent，供只读检查使用。

    逐页走 Slide 校验（保留字段裁剪规则），但用 model_construct 绕过
    DeckContent 的 6~18 页限制：页数异常的历史课件也应该能被检查，而不是直接报错。
    """
    slides = [Slide.model_validate(s) for s in row.get("slides") or []]
    return DeckContent.model_construct(
        title=row.get("title") or "",
        subtitle=row.get("subtitle"),
        audience=row.get("audience") or "",
        slides=slides,
    )


def deck_fingerprint(row: Dict[str, Any]) -> str:
    """当前课件内容指纹（不是版本号：项目目前没有版本机制）。"""
    payload = json.dumps(
        {
            "title": row.get("title") or "",
            "subtitle": row.get("subtitle"),
            "audience": row.get("audience") or "",
            "slides": row.get("slides") or [],
        },
        ensure_ascii=False, sort_keys=True,
    )
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_summary(
    deck: DeckContent, issues: List[QCIssue], lecture_rows: List[Dict[str, Any]]
) -> Dict[str, Any]:
    by_severity = {"critical": 0, "major": 0, "minor": 0}
    by_dimension: Dict[str, int] = {}
    by_check: Dict[str, int] = {}
    for it in issues:
        by_severity[it.severity] += 1
        by_dimension[it.dimension] = by_dimension.get(it.dimension, 0) + 1
        by_check[it.check] = by_check.get(it.check, 0) + 1
    return {
        "issue_count": len(issues),
        "by_severity": by_severity,
        "by_dimension": by_dimension,
        "by_check": by_check,
        "slide_count": len(deck.slides),
        "lecture_rows": len(lecture_rows),
    }


def check_applicability(
    deck: DeckContent, lecture: LectureCheckOutcome
) -> Dict[str, int]:
    """每个检查点当前课件有多少个适用对象；0 表示该检查点无事可做。

    计数条件与 check_deck_structured / run_lecture_check 的判定条件一一对应，
    由 tests/test_qc_coverage.py 交叉验证：任何产生问题的检查点，适用对象数必须 > 0。
    """
    slides = deck.slides
    bodies = [s for s in slides if s.layout != "cover"]
    covers = len(slides) - len(bodies)
    has_slides = 1 if slides else 0

    def count_layout(name: str) -> int:
        return sum(1 for s in bodies if s.layout == name)

    return {
        "P1": covers,
        "P2": covers,
        "P3": len(bodies),
        "P4": len(bodies),
        "P5": sum(1 for s in bodies if POINT_CAPS.get(s.layout, 5)),
        "P6": sum(1 for s in bodies if s.code and s.layout in CODE_LINE_CAPS),
        "C1": len(bodies),
        "C2": count_layout("code"),
        "C3": count_layout("concept"),
        "C4": count_layout("answer"),
        "C5": count_layout("compare"),
        "C6": count_layout("flow"),
        "C7": count_layout("mistakes"),
        "C8": count_layout("bullets"),
        "C9": len(bodies),
        "C10": len(bodies),
        "D1": sum(1 for s in bodies if s.layout in ("code", "result", "case") and s.code),
        "S1": has_slides,
        "S2": has_slides,
        "S3": sum(1 for s in slides if s.layout == "exercise"),
        "S4": sum(
            1 for i, s in enumerate(slides)
            if s.layout == "exercise" and i + 1 < len(slides)
            and slides[i + 1].layout == "answer"
        ),
        "S5": has_slides,
        "S6": has_slides,
        "L1": lecture.segments_checked,
        "L2": lecture.rows_examined,
    }


def build_coverage(
    issues: List[QCIssue],
    applicable: Dict[str, int],
    unverified: Optional[Dict[str, int]] = None,
    unverified_reasons: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """如实描述本批覆盖范围。

    状态语义：
    - not_applicable：当前课件没有该检查点的适用对象（适用对象数为 0）
    - executed_with_issues：实际检查了适用对象，并发现问题
    - unverified：存在适用对象，但无法完成有效验证（例如内容在检查前已被裁剪）
    - executed_passed：至少有一个适用对象被实际检查，且没有发现问题
    - not_implemented：检查点尚未实现（本批 25 个检查点全部已实现，恒为 0）

    没有任何适用对象的检查点一律记为 not_applicable，不计入通过。
    """
    unverified = unverified or {}
    unverified_reasons = unverified_reasons or {}

    counts: Dict[str, int] = {}
    for it in issues:
        counts[it.check] = counts.get(it.check, 0) + 1

    checks = []
    for code in IMPLEMENTED_CHECKS:
        spec = RULE_SPECS[code]
        n = counts.get(code, 0)
        applicable_count = applicable.get(code, 0)
        unverified_count = min(unverified.get(code, 0), applicable_count)
        if applicable_count <= 0:
            status = "not_applicable"
        elif n:
            status = "executed_with_issues"
        elif unverified_count:
            status = "unverified"
        else:
            status = "executed_passed"
        entry = {
            "check": code,
            "rule_id": spec.rule_id,
            "dimension": spec.dimension,
            "name": spec.name,
            "status": status,
            "issue_count": n,
            "applicable_count": applicable_count,
            "unverified_count": unverified_count,
        }
        if unverified_count:
            entry["unverified_reason"] = unverified_reasons.get(code, "")
        checks.append(entry)

    status_counts = {
        "executed_passed": 0,
        "executed_with_issues": 0,
        "not_applicable": 0,
        "unverified": 0,
        "not_implemented": 0,
    }
    for c in checks:
        status_counts[c["status"]] += 1

    total_checks = len(IMPLEMENTED_CHECKS)
    check_summary = {"total_checks": total_checks, **status_counts}

    implemented_dimensions = sorted({spec.dimension for spec in RULE_SPECS.values()})
    dimension_summary = {
        "total_dimensions": len(implemented_dimensions) + len(UNIMPLEMENTED_DIMENSIONS),
        "implemented_dimensions": len(implemented_dimensions),
        # 五个已实现维度下的检查点全部已实现，没有"部分实现"的维度
        "partially_implemented_dimensions": 0,
        "not_implemented_dimensions": len(UNIMPLEMENTED_DIMENSIONS),
    }

    denominator = total_checks - status_counts["not_applicable"]
    executed = status_counts["executed_passed"] + status_counts["executed_with_issues"]
    coverage_rate = {
        "executed": executed,
        "denominator": denominator,
        "rate": round(executed / denominator, 4) if denominator else None,
        "status": "computed" if denominator else "not_applicable",
        "definition": (
            "分母 = 已实现检查点数 - not_applicable 数；"
            "已执行 = executed_passed + executed_with_issues；"
            "unverified 与 not_implemented 计入分母但不计入已执行，"
            "因此覆盖率低于 1 表示有检查点无法完成验证或尚未实现；"
            "这不是质量评分。"
        ),
    }

    return {
        "implemented_checks": total_checks,
        "rule_checks": total_checks,
        "llm_checks": 0,
        "unimplemented_dimensions": list(UNIMPLEMENTED_DIMENSIONS),
        "implemented_dimension_names": implemented_dimensions,
        "checks": checks,
        # 全部为检查点数量；旧字段名保留，内容口径已修正
        "status_summary": check_summary,
        "check_summary": check_summary,
        "dimension_summary": dimension_summary,
        "coverage_rate": coverage_rate,
    }


def run_rule_check(
    deck: DeckContent,
    lecture_rows: List[Dict[str, Any]],
    report_id: str,
    deck_id: str,
) -> Tuple[List[QCIssue], Dict[str, Any], Dict[str, Any]]:
    """执行全部确定性规则，返回 (issues, summary, coverage)。"""
    deck_outcome = run_deck_check(deck, report_id, deck_id)
    lecture_outcome = run_lecture_check(deck.slides, lecture_rows, report_id, deck_id)
    issues = deck_outcome.issues + lecture_outcome.issues
    summary = build_summary(deck, issues, lecture_rows)
    coverage = build_coverage(
        issues,
        check_applicability(deck, lecture_outcome),
        deck_outcome.unverified,
        deck_outcome.unverified_reasons,
    )
    return issues, summary, coverage


def sort_issues(issues: List[QCIssue]) -> List[QCIssue]:
    """默认排序：严重度（critical → major → minor），再按页码，最后按 issue_id。"""
    return sorted(
        issues,
        key=lambda it: (
            SEVERITY_ORDER[it.severity],
            it.page_index if it.page_index is not None else 10**6,
            it.issue_id,
        ),
    )
