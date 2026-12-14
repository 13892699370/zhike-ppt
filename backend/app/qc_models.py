"""结构化质检数据模型（第三阶段第二批 · 批次 0）。

本模块只定义数据结构，不含检查逻辑，也不读写数据库。

批次 0 只实现确定性规则，因此 source 固定为 rule，不提供 llm / human。
"""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

# 规则版本：判定逻辑、证据格式或文案发生变化时必须递增，
# 否则历史报告会被误认为与当前规则一致。
# 2026-12-11.2：allowed_targets 改为严格镜像 SlideView 真实渲染（L1 判定范围变化），
# 覆盖率状态改为按适用对象判定并新增 unverified（证据格式变化）。
RULE_VERSION = "2026-12-11.2"

Severity = Literal["critical", "major", "minor"]
# 批次 0 / 0.1 是确定性规则引擎，只会产出 confirmed。
# suspected / needs_confirm / unverified 留给后续需要判断置信度的检查，
# 在实现之前不得当作已有能力对外宣传。
IssueStatus = Literal["confirmed", "suspected", "needs_confirm", "unverified"]
# 批次 0 只允许 rule；llm / human 留到后续批次再放开
IssueSource = Literal["rule"]
Dimension = Literal["structure", "content", "page", "code", "lecture"]
FixLevel = Literal["auto", "confirm", "manual"]
EvidenceType = Literal[
    "text_quote", "missing_field", "limit_exceeded",
    "duplicate", "structural", "invalid_target",
]

# 排序用：critical → major → minor
SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2}

# 本批未实现的维度：必须如实出现在 coverage 里，不能当作通过
UNIMPLEMENTED_DIMENSIONS = [
    "knowledge_accuracy",
    "teaching_method",
    "visual_review",
    "lecture_semantic_quality",
]


class IssueEvidence(BaseModel):
    """问题证据。不同证据类型要求不同字段，缺少必要字段时直接拒绝构造。"""

    model_config = ConfigDict(extra="forbid")

    type: EvidenceType
    field: Optional[str] = None
    actual_value: Optional[str] = None
    expected: Optional[str] = None
    quote: Optional[str] = None
    limit: Optional[int] = None
    actual: Optional[int] = None
    other_page_index: Optional[int] = None
    allowed_targets: Optional[List[str]] = None
    segment_index: Optional[int] = None
    note: Optional[str] = None

    @model_validator(mode="after")
    def _check_shape(self) -> "IssueEvidence":
        if self.type == "text_quote" and not (self.quote or "").strip():
            raise ValueError("text_quote 证据必须包含非空 quote")
        if self.type == "missing_field":
            if not self.field:
                raise ValueError("missing_field 证据必须包含 field")
            # 字段缺失时没有原文可引用，伪造 quote 会让报告看起来有据可查
            if self.quote is not None:
                raise ValueError("missing_field 证据没有原文可引用，不得填写 quote")
        if self.type == "limit_exceeded" and self.limit is None:
            raise ValueError("limit_exceeded 证据必须包含 limit")
        if self.type == "duplicate":
            if self.other_page_index is None:
                raise ValueError("duplicate 证据必须包含 other_page_index")
            if not (self.quote or "").strip():
                raise ValueError("duplicate 证据必须包含非空 quote")
        if self.type == "invalid_target" and self.allowed_targets is None:
            raise ValueError("invalid_target 证据必须包含 allowed_targets")
        return self


class QCIssue(BaseModel):
    """一条可定位、可追溯的质检问题。"""

    model_config = ConfigDict(extra="forbid")

    issue_id: str
    report_id: str
    deck_id: Optional[str] = None
    dimension: Dimension
    check: str
    severity: Severity
    status: IssueStatus
    source: IssueSource = "rule"
    # 从 0 开始，与前端页面索引一致；整份课件级问题为 None
    page_index: Optional[int] = None
    # 页面元素 ref，命名与前端 data-lecture-ref 一致；无法定位到元素时为 None
    ref: Optional[str] = None
    # ref 指向的元素当前是否真实存在于页面上：
    # 缺失/被隐藏的元素 ref 为 False，前端据此避免高亮落空
    ref_present: Optional[bool] = None
    what: str
    evidence: IssueEvidence
    why: str
    suggestion: str
    fix_level: FixLevel
    # 只代表规则执行的确定性，不代表系统对教学正确性的整体置信度
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    rule_id: str
    rule_version: str = RULE_VERSION


class QCCheckRequest(BaseModel):
    mode: str = "rule_only"


CheckStatus = Literal[
    "executed_passed", "executed_with_issues", "not_applicable", "unverified", "not_implemented",
]


class QCCoverageCheck(BaseModel):
    """单个检查点的覆盖状态。

    extra="allow" 与全默认值是为了让旧报告里已经落库的 coverage 仍能通过校验。
    """

    model_config = ConfigDict(extra="allow")

    check: str
    rule_id: str = ""
    dimension: str = ""
    name: str = ""
    status: CheckStatus
    issue_count: int = 0
    applicable_count: int = 0
    unverified_count: int = 0
    unverified_reason: Optional[str] = None


class QCCheckSummary(BaseModel):
    """检查点数量统计：所有字段的单位都是"检查点个数"。"""

    model_config = ConfigDict(extra="allow")

    total_checks: int = 0
    executed_passed: int = 0
    executed_with_issues: int = 0
    not_applicable: int = 0
    unverified: int = 0
    not_implemented: int = 0


class QCDimensionSummary(BaseModel):
    """维度数量统计：所有字段的单位都是"维度个数"。"""

    model_config = ConfigDict(extra="allow")

    total_dimensions: int = 0
    implemented_dimensions: int = 0
    partially_implemented_dimensions: int = 0
    not_implemented_dimensions: int = 0


class QCCoverageRate(BaseModel):
    """覆盖率：明确分母与口径，不作为质量评分。"""

    model_config = ConfigDict(extra="allow")

    executed: int = 0
    denominator: int = 0
    rate: Optional[float] = None
    status: str = "not_applicable"
    definition: str = ""


class QCCoverage(BaseModel):
    model_config = ConfigDict(extra="allow")

    implemented_checks: int = 0
    rule_checks: int = 0
    llm_checks: int = 0
    unimplemented_dimensions: List[str] = Field(default_factory=list)
    implemented_dimension_names: List[str] = Field(default_factory=list)
    checks: List[QCCoverageCheck] = Field(default_factory=list)
    # status_summary 与 check_summary 内容一致：前者是旧字段名，后者是明确命名
    status_summary: QCCheckSummary = Field(default_factory=QCCheckSummary)
    check_summary: QCCheckSummary = Field(default_factory=QCCheckSummary)
    dimension_summary: QCDimensionSummary = Field(default_factory=QCDimensionSummary)
    coverage_rate: QCCoverageRate = Field(default_factory=QCCoverageRate)


class QCReportSummary(BaseModel):
    report_id: str
    deck_id: str
    deck_fingerprint: str
    mode: str
    status: str
    issue_count: int
    duration_ms: Optional[float] = None
    created_at: str
    rule_version: str
    coverage: QCCoverage
    summary: Dict[str, Any]


class QCReportDetail(QCReportSummary):
    issues: List[QCIssue]
