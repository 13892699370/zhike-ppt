from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


CODE_MAX_LINES = 14
CODE_MAX_LINE_CHARS = 70
OUTPUT_MAX_LINES = 6
OUTPUT_MAX_LINE_CHARS = 70


def _clip_lines(text: str, max_lines: int, max_chars: int) -> str:
    lines = [ln[:max_chars] for ln in text.split("\n")[:max_lines]]
    return "\n".join(lines)


class SlideCode(BaseModel):
    language: str = ""
    content: str = ""
    output: Optional[str] = None

    @model_validator(mode="after")
    def clamp_code(self) -> "SlideCode":
        self.content = _clip_lines(self.content, CODE_MAX_LINES, CODE_MAX_LINE_CHARS)
        if self.output:
            self.output = _clip_lines(self.output, OUTPUT_MAX_LINES, OUTPUT_MAX_LINE_CHARS)
        return self


class SlidePoint(BaseModel):
    text: str
    highlight: bool = False

    @field_validator("text")
    @classmethod
    def clamp_text(cls, v: str) -> str:
        v = v.strip()
        return v[:120]


# 单条文本的硬上限：超出会被截断，PPTX 排版器据此保证投影可读。
# 前端预览与 PPTX 使用同一份数据，因此这里的上限同时约束两处显示。
TEXT_LIMITS = {
    "explanation": 170,
    "scenario": 160,
    "example": 150,
    "note": 100,
    "tagline": 60,
    "en_title": 60,
    "category": 20,
    "level": 20,
    "subtitle": 80,
}


class FlowStep(BaseModel):
    label: str = ""
    desc: str = ""

    @field_validator("label", "desc")
    @classmethod
    def clamp_flow(cls, v: str) -> str:
        return v.strip()[:80]


class CompareRow(BaseModel):
    aspect: str = ""
    a: str = ""
    b: str = ""

    @field_validator("aspect")
    @classmethod
    def clamp_aspect(cls, v: str) -> str:
        return v.strip()[:20]

    @field_validator("a", "b")
    @classmethod
    def clamp_cell(cls, v: str) -> str:
        return v.strip()[:60]


class CompareSpec(BaseModel):
    a_name: str = ""
    b_name: str = ""
    rows: List[CompareRow] = Field(default_factory=list)


class Mistake(BaseModel):
    wrong: str = ""
    fix: str = ""
    why: str = ""

    @field_validator("wrong", "fix")
    @classmethod
    def clamp_code(cls, v: str) -> str:
        return v.strip()[:70]

    @field_validator("why")
    @classmethod
    def clamp_why(cls, v: str) -> str:
        return v.strip()[:100]


class Solution(BaseModel):
    q: str = ""
    a: str = ""
    why: str = ""

    @field_validator("q")
    @classmethod
    def clamp_q(cls, v: str) -> str:
        return v.strip()[:60]

    @field_validator("a")
    @classmethod
    def clamp_a(cls, v: str) -> str:
        return v.strip()[:90]

    @field_validator("why")
    @classmethod
    def clamp_why(cls, v: str) -> str:
        return v.strip()[:110]


SlideLayout = Literal[
    "cover", "bullets", "code", "summary", "exercise",
    "intro", "objectives", "concept", "result", "case",
    "compare", "flow", "mistakes", "answer",
]

CoverTheme = Literal["code", "math", "physics", "history", "general"]


class Slide(BaseModel):
    layout: SlideLayout = "bullets"
    title: str = ""
    subtitle: Optional[str] = None
    points: List[SlidePoint] = Field(default_factory=list)
    code: Optional[SlideCode] = None
    explanation: Optional[str] = None
    note: Optional[str] = None
    # 封面视觉主题元素
    theme: Optional[CoverTheme] = None
    en_title: Optional[str] = None
    category: Optional[str] = None
    level: Optional[str] = None
    tagline: Optional[str] = None
    # 深度教学内容
    scenario: Optional[str] = None
    example: Optional[str] = None
    steps: List[SlidePoint] = Field(default_factory=list)
    flow: List[FlowStep] = Field(default_factory=list)
    compare: Optional[CompareSpec] = None
    mistakes: List[Mistake] = Field(default_factory=list)
    solutions: List[Solution] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def clamp_title(cls, v: str) -> str:
        return v.strip()[:60]

    @field_validator("points", "steps", mode="before")
    @classmethod
    def coerce_points(cls, v):
        if isinstance(v, list):
            return [{"text": x} if isinstance(x, str) else x for x in v]
        return v

    @field_validator("flow", mode="before")
    @classmethod
    def coerce_flow(cls, v):
        if isinstance(v, list):
            return [{"label": x} if isinstance(x, str) else x for x in v]
        return v

    @field_validator("code", mode="before")
    @classmethod
    def coerce_code(cls, v):
        if isinstance(v, str):
            return {"language": "python", "content": v}
        return v

    @field_validator("theme", mode="before")
    @classmethod
    def drop_unknown_theme(cls, v):
        # 模型偶尔会给出枚举外的学科（如 chemistry），这只是封面配色，丢弃即可，
        # 不能因此让整份课件生成失败。
        return v if v in ("code", "math", "physics", "history", "general", None) else None

    @model_validator(mode="after")
    def clamp_long_text(self) -> "Slide":
        for field, limit in TEXT_LIMITS.items():
            value = getattr(self, field, None)
            if isinstance(value, str) and len(value) > limit:
                setattr(self, field, value[: limit - 1].rstrip() + "…")
        return self


class DeckContent(BaseModel):
    """LLM 输出的完整课件内容。"""

    title: str = ""
    subtitle: Optional[str] = None
    audience: str = "零基础学生"
    slides: List[Slide] = Field(min_length=6, max_length=18)


class OutlineSlide(BaseModel):
    title: str
    purpose: str = ""
    layout: SlideLayout = "bullets"


class Outline(BaseModel):
    title: str
    subtitle: Optional[str] = None
    audience: str = "零基础学生"
    goals: List[str] = Field(default_factory=list)
    slides: List[OutlineSlide] = Field(min_length=6, max_length=18)


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=500)
    # 客户端可自带任务编号，生成过程中即可查询进度与取消；不传则由后端分配
    task_id: Optional[str] = None

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, v: str) -> str:
        return v.strip()


class DeckResponse(BaseModel):
    id: str
    title: str
    subtitle: Optional[str] = None
    audience: str
    prompt: str
    slides: List[Slide]
    created_at: str


class DeckSummary(BaseModel):
    id: str
    title: str
    subtitle: Optional[str] = None
    audience: str
    slide_count: int
    created_at: str
    updated_at: str
    cover_slide: Optional[Slide] = None


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=60)

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str) -> str:
        # min_length 只看原始长度，全是空格的名字会通过校验并把课件改成空标题
        v = v.strip()
        if not v:
            raise ValueError("课程名称不能为空")
        return v


class LectureRequest(BaseModel):
    slide_index: int = Field(ge=0, le=30)


class LectureSegment(BaseModel):
    text: str
    target: str


class LectureResponse(BaseModel):
    slide_index: int
    segments: List[LectureSegment]


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=600)