# -*- coding: utf-8 -*-
"""生成《智课 PPT · 智能体应用说明文档》PDF。"""

import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate, Flowable, Frame, HRFlowable, Image, KeepTogether,
    NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.lib import textsplit as _textsplit
from reportlab.platypus import paragraph as _paragraph

# reportlab 的 CJK 行首禁则名单只含日文标点，补上中文全角标点，避免行首出现「，；：？！」
_NO_LINE_START = "，；：？！》”’"
_textsplit.ALL_CANNOT_START += _NO_LINE_START
_paragraph.ALL_CANNOT_START += _NO_LINE_START

ROOT = r"F:\tz"
IMG = os.path.join(ROOT, "deliverables", "img")
OUT = os.path.join(ROOT, "deliverables", "智课PPT-说明文档.pdf")

PAGE_W, PAGE_H = A4
MARGIN = 2 * cm
CW = PAGE_W - 2 * MARGIN

# ---------- 配色 ----------
BRAND = colors.HexColor("#4F46E5")
BRAND_DEEP = colors.HexColor("#3730A3")
VIOLET = colors.HexColor("#7C3AED")
NIGHT = colors.HexColor("#1E1B4B")
INK = colors.HexColor("#111827")
BODY = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#6B7280")
LINE = colors.HexColor("#E5E7EB")
LINE_DARK = colors.HexColor("#D1D5DB")
SOFT = colors.HexColor("#FAFAFF")
SOFT_VIOLET = colors.HexColor("#F5F3FF")
SOFT_INDIGO = colors.HexColor("#EEF2FF")
EDGE = colors.HexColor("#E0E7FF")
WHITE = colors.white


# ---------- 字体 ----------
def register_fonts() -> str:
    regular = r"C:\Windows\Fonts\msyh.ttc"
    bold = r"C:\Windows\Fonts\msyhbd.ttc"
    if os.path.exists(regular) and os.path.exists(bold):
        try:
            pdfmetrics.registerFont(TTFont("ZK", regular, subfontIndex=0))
            pdfmetrics.registerFont(TTFont("ZK-Bold", bold, subfontIndex=0))
            pdfmetrics.registerFontFamily(
                "ZK", normal="ZK", bold="ZK-Bold", italic="ZK", boldItalic="ZK-Bold"
            )
            return "ZK"
        except Exception as exc:  # noqa: BLE001
            print("YaHei 加载失败，回退 STSong-Light:", exc)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


F = register_fonts()

# ---------- 样式 ----------
S = {}
S["cover_pill"] = ParagraphStyle(
    "cover_pill", fontName=F, fontSize=9.5, leading=14, textColor=colors.HexColor("#C7D2FE"),
)
S["cover_title"] = ParagraphStyle(
    "cover_title", fontName=F, fontSize=34, leading=44, textColor=WHITE, spaceAfter=2,
)
S["cover_sub"] = ParagraphStyle(
    "cover_sub", fontName=F, fontSize=15, leading=24, textColor=colors.HexColor("#E0E7FF"),
)
S["cover_meta_label"] = ParagraphStyle(
    "cover_meta_label", fontName=F, fontSize=9, leading=16, textColor=colors.HexColor("#A5B4FC"),
)
S["cover_meta_value"] = ParagraphStyle(
    "cover_meta_value", fontName=F, fontSize=10.5, leading=16, textColor=WHITE,
)
S["cover_foot"] = ParagraphStyle(
    "cover_foot", fontName=F, fontSize=9, leading=14, textColor=colors.HexColor("#A5B4FC"),
)
S["h1"] = ParagraphStyle(
    "h1", fontName=F, fontSize=16, leading=24, textColor=NIGHT,
)
S["h2"] = ParagraphStyle(
    "h2", fontName=F, fontSize=12, leading=19, textColor=BRAND_DEEP,
)
S["body"] = ParagraphStyle(
    "body", fontName=F, fontSize=10.5, leading=18, textColor=BODY,
    alignment=TA_JUSTIFY, wordWrap="CJK", spaceAfter=6,
)
S["bullet"] = ParagraphStyle(
    "bullet", fontName=F, fontSize=10.5, leading=18, textColor=BODY,
    alignment=TA_JUSTIFY, wordWrap="CJK", leftIndent=15, bulletIndent=2, spaceAfter=4,
    bulletFontName=F, bulletFontSize=9, bulletColor=BRAND,
)
S["small"] = ParagraphStyle(
    "small", fontName=F, fontSize=9.5, leading=15, textColor=MUTED, spaceAfter=4,
)
S["callout_title"] = ParagraphStyle(
    "callout_title", fontName=F, fontSize=10.5, leading=16, textColor=BRAND_DEEP, spaceAfter=3,
)
S["callout_body"] = ParagraphStyle(
    "callout_body", fontName=F, fontSize=10, leading=16.5, textColor=BODY,
    alignment=TA_JUSTIFY, wordWrap="CJK",
)
S["code"] = ParagraphStyle(
    "code", fontName=F, fontSize=9.5, leading=16, textColor=colors.HexColor("#334155"),
)
S["cell"] = ParagraphStyle("cell", fontName=F, fontSize=9, leading=14, textColor=BODY)
S["cell_key"] = ParagraphStyle("cell_key", fontName=F, fontSize=9, leading=14, textColor=NIGHT)
S["cell_hi"] = ParagraphStyle("cell_hi", fontName=F, fontSize=9, leading=14, textColor=BRAND_DEEP)
S["cellh"] = ParagraphStyle("cellh", fontName=F, fontSize=9, leading=14, textColor=WHITE)
S["caption"] = ParagraphStyle(
    "caption", fontName=F, fontSize=9, leading=13, textColor=MUTED, alignment=TA_CENTER, spaceBefore=5,
)
S["kpi_label"] = ParagraphStyle("kpi_label", fontName=F, fontSize=9, leading=13, textColor=MUTED)
S["kpi_value"] = ParagraphStyle(
    "kpi_value", fontName=F, fontSize=17, leading=24, textColor=BRAND, spaceBefore=2, spaceAfter=1,
)
S["kpi_sub"] = ParagraphStyle("kpi_sub", fontName=F, fontSize=9, leading=13, textColor=MUTED)
S["ref"] = ParagraphStyle(
    "ref", fontName=F, fontSize=9.5, leading=15.5, textColor=BODY,
    leftIndent=22, firstLineIndent=-22, spaceAfter=3,
)
S["toc0"] = ParagraphStyle(
    "toc0", fontName=F, fontSize=10.5, leading=16, textColor=NIGHT,
)
S["toc1"] = ParagraphStyle(
    "toc1", fontName=F, fontSize=9, leading=13.5, textColor=MUTED, leftIndent=18,
)


# ---------- 自定义流式对象 ----------
class Heading(Flowable):
    """左侧色条 + 标题文本，并可写入目录。"""

    def __init__(self, text, level=1, toc=True):
        super().__init__()
        self.text = text
        self.toc_text = text
        self.toc_level = (level - 1) if toc else None
        self.style = S["h1"] if level == 1 else S["h2"]
        self.bar_w = 4.5 if level == 1 else 2.5
        self.gap = 9
        self.spaceBefore = 18 if level == 1 else 11
        self.spaceAfter = 8 if level == 1 else 5
        self.keepWithNext = True
        self.para = Paragraph(text, self.style)

    def wrap(self, availWidth, availHeight):
        self.availWidth = availWidth
        _, h = self.para.wrap(availWidth - self.bar_w - self.gap, availHeight)
        self.height = max(h, self.style.leading * 0.82)
        return availWidth, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(BRAND if self.toc_level == 0 else VIOLET)
        c.rect(0, 0, self.bar_w, self.height, stroke=0, fill=1)
        self.para.drawOn(c, self.bar_w + self.gap, 0)


class ZKDocTemplate(BaseDocTemplate):
    def afterFlowable(self, flowable):
        level = getattr(flowable, "toc_level", None)
        if level is not None:
            self.notify("TOCEntry", (level, flowable.toc_text, self.page))


class NumberedCanvas(canvas.Canvas):
    """两遍渲染，便于页脚显示「第 X 页 / 共 Y 页」。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_states = []

    def showPage(self):
        self._saved_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_states)
        for state in self._saved_states:
            self.__dict__.update(state)
            self._draw_footer(total)
            super().showPage()
        super().save()

    def _draw_footer(self, total):
        if self._pageNumber == 1:
            return
        self.saveState()
        y = 1.3 * cm
        self.setStrokeColor(LINE)
        self.setLineWidth(0.5)
        self.line(MARGIN, y + 12, PAGE_W - MARGIN, y + 12)
        self.setFont(F, 8.5)
        self.setFillColor(MUTED)
        self.drawString(MARGIN, y, "智课 PPT · 智能体应用说明文档")
        self.drawRightString(PAGE_W - MARGIN, y, f"第 {self._pageNumber} 页 / 共 {total} 页")
        self.restoreState()


def draw_cover(c, doc):
    c.saveState()
    c.linearGradient(0, PAGE_H, PAGE_W, 0, [NIGHT, BRAND_DEEP, VIOLET])
    c.setFillColor(colors.Color(1, 1, 1, alpha=0.05))
    c.circle(PAGE_W - 2.2 * cm, PAGE_H - 3.0 * cm, 5.4 * cm, stroke=0, fill=1)
    c.setFillColor(colors.Color(1, 1, 1, alpha=0.04))
    c.circle(PAGE_W - 5.5 * cm, 3.0 * cm, 7.5 * cm, stroke=0, fill=1)

    # 品牌标记：白色圆角方块 + 播放三角
    x, y, size = MARGIN + 0.4 * cm, PAGE_H - 3.3 * cm, 40
    c.setFillColor(WHITE)
    c.roundRect(x, y, size, size, 9, stroke=0, fill=1)
    c.setFillColor(BRAND)
    p = c.beginPath()
    p.moveTo(x + size * 0.36, y + size * 0.28)
    p.lineTo(x + size * 0.74, y + size * 0.5)
    p.lineTo(x + size * 0.36, y + size * 0.72)
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    c.restoreState()


def draw_header(c, doc):
    if doc.page == 1:
        return
    c.saveState()
    y = PAGE_H - 1.55 * cm
    c.setFillColor(BRAND)
    c.roundRect(MARGIN, y - 1, 9, 9, 2.2, stroke=0, fill=1)
    c.setFont(F, 8.5)
    c.setFillColor(INK)
    c.drawString(MARGIN + 15, y, "智课 PPT · 说明文档")
    c.setFillColor(MUTED)
    c.drawRightString(PAGE_W - MARGIN, y, "AI 教学课件生成平台")
    c.setStrokeColor(LINE)
    c.setLineWidth(0.5)
    c.line(MARGIN, y - 10, PAGE_W - MARGIN, y - 10)
    c.restoreState()


# ---------- 内容工具 ----------
story = []
A = story.append


def P(text, style="body"):
    A(Paragraph(text, S[style]))


def B(text):
    A(Paragraph(text, S["bullet"], bulletText="•"))


def H1(text, toc=True):
    A(Heading(text, 1, toc))


def H2(text, toc=True):
    A(Heading(text, 2, toc))


def callout(title, lines, tone="violet"):
    bg, edge, bar = (SOFT_VIOLET, EDGE, BRAND) if tone == "violet" else (SOFT, LINE, MUTED)
    inner = [Paragraph(f"<b>{title}</b>", S["callout_title"])]
    inner += [Paragraph(t, S["callout_body"]) for t in lines]
    t = Table([[inner]], colWidths=[CW])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.5, edge),
        ("LINEBEFORE", (0, 0), (0, -1), 3, bar),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    A(t)
    A(Spacer(1, 10))


def codebox(lines):
    t = Table([[[Paragraph(l, S["code"]) for l in lines]]], colWidths=[CW])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("LINEBEFORE", (0, 0), (0, -1), 2.5, LINE_DARK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    A(t)
    A(Spacer(1, 10))


def table(headers, rows, widths, highlight_col=None, key_col=True):
    data = [[Paragraph(h, S["cellh"]) for h in headers]]
    for r in rows:
        line = []
        for i, c in enumerate(r):
            if highlight_col is not None and i == highlight_col:
                line.append(Paragraph(c, S["cell_hi"]))
            elif key_col and i == 0:
                line.append(Paragraph(f"<b>{c}</b>", S["cell_key"]))
            else:
                line.append(Paragraph(c, S["cell"]))
        data.append(line)

    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_DEEP),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, BRAND),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, LINE),
        ("LINEBELOW", (0, -1), (-1, -1), 0.8, LINE_DARK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, SOFT]),
    ]
    if highlight_col is not None:
        style += [
            ("BACKGROUND", (highlight_col, 1), (highlight_col, -1), SOFT_INDIGO),
            ("LINEBEFORE", (highlight_col, 0), (highlight_col, -1), 1, EDGE),
            ("LINEAFTER", (highlight_col, 0), (highlight_col, -1), 1, EDGE),
        ]
    t.setStyle(TableStyle(style))
    A(t)
    A(Spacer(1, 12))


def figure_cell(name, caption, width):
    path = os.path.join(IMG, name)
    iw, ih = ImageReader(path).getSize()
    im = Image(path, width=width, height=width * ih / iw)
    box = Table([[im]], colWidths=[width], hAlign="LEFT")
    box.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, LINE_DARK),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return [box, Paragraph(caption, S["caption"])]


def figure_row(text_lines, name, caption, img_cm, side="right"):
    """图文左右对照：文字与截图并排，避免竖版截图占满整页。"""
    width = img_cm * cm
    gap = 0.7 * cm
    text_w = CW - width - gap
    text_cell = [Paragraph(t, S["body"]) for t in text_lines]
    pic_cell = figure_cell(name, caption, width)
    if side == "right":
        data = [[text_cell, "", pic_cell]]
        widths = [text_w, gap, width]
    else:
        data = [[pic_cell, "", text_cell]]
        widths = [width, gap, text_w]
    t = Table(data, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    A(KeepTogether([t]))
    A(Spacer(1, 16))


def kpi_cards(items):
    cards = []
    for label, value, sub in items:
        card = Table([[[
            Paragraph(label, S["kpi_label"]),
            Paragraph(value, S["kpi_value"]),
            Paragraph(sub, S["kpi_sub"]),
        ]]], colWidths=[(CW - 16) / 3])
        card.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), SOFT_VIOLET),
            ("BOX", (0, 0), (-1, -1), 0.5, EDGE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ]))
        cards.append(card)
    outer = Table([cards], colWidths=[CW / 3] * 3, hAlign="LEFT")
    outer.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, -1), 0),
        ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
        ("LEFTPADDING", (1, 0), (1, -1), 8),
        ("RIGHTPADDING", (0, 0), (0, -1), 8),
        ("RIGHTPADDING", (1, 0), (1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    A(outer)
    A(Spacer(1, 12))


# =====================================================================
# 封面
# =====================================================================
A(Spacer(1, 3.4 * cm))
P("智能体应用 · 说明文档", "cover_pill")
A(Spacer(1, 10))
P("智课 PPT", "cover_title")
P("AI 教学课件生成平台", "cover_sub")
A(Spacer(1, 12))
A(HRFlowable(width="18%", thickness=2.5, color=WHITE, hAlign="LEFT", spaceBefore=2, spaceAfter=20))
P("一句课程描述，生成可直接上课、可二次编辑的真实 PPTX 课件；"
  "内置 AI 老师语音讲解与元素级同步高亮。", "cover_meta_value")
A(Spacer(1, 26))

meta = [
    ("在线访问", "https://zhike-ppt-gtsvu5458fb.qoder.zone"),
    ("交付包", "智课PPT-智能体应用.zip（源码 + 运行说明）"),
    ("技术栈", "Next.js 15 · FastAPI · python-pptx · Edge Function"),
    ("文档用途", "参赛申报材料 · 科学性 / 先进性 / 市场效益论证"),
]
meta_tbl = Table(
    [[Paragraph(k, S["cover_meta_label"]), Paragraph(v, S["cover_meta_value"])] for k, v in meta],
    colWidths=[2.6 * cm, CW - 2.6 * cm], hAlign="LEFT",
)
meta_tbl.setStyle(TableStyle([
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("TOPPADDING", (0, 0), (-1, -1), 5),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.Color(1, 1, 1, alpha=0.16)),
]))
A(meta_tbl)
A(Spacer(1, 30))
P("本文件由项目源码与实际运行结果整理，所有功能均已在线部署验证。", "cover_foot")

A(NextPageTemplate("content"))
A(PageBreak())

# =====================================================================
# 目录
# =====================================================================
A(Heading("目录", 1, toc=False))
toc = TableOfContents()
toc.levelStyles = [S["toc0"], S["toc1"]]
toc.dotsMinLevel = 0
A(toc)
A(Spacer(1, 18))
callout(
    "本文档对应评审要点",
    [
        "科学性与先进性 → 第八章（含与现有技术的对比分析、实质性技术特点、显著进步）",
        "使用说明 → 第七章；技术特点与优势 → 第九章",
        "适用范围与推广前景 → 第十章；市场分析与经济效益预测 → 第十一章",
        "技术性分析所引依据见文末参考文献 [1]–[14]。",
    ],
)
A(Spacer(1, 6))

# =====================================================================
# 一、产品概述
# =====================================================================
H1("一、产品概述")
P("智课 PPT 面向教师与师范生，把一句课程描述变成一堂可以直接上课的课件。用户输入教学主题与对象，"
  "AI 智能体自动完成需求分析、大纲规划、内容生成、质量检查与 PPTX 排版，产出可下载、可二次编辑的真实 PowerPoint 文件；"
  "同时提供网页端预览、自动播放、全屏演示与 AI 老师语音讲解（文字同步高亮）。")
callout(
    "三条产品底线",
    [
        "<b>真实 AI</b>：未配置密钥时明确提示，绝不伪造生成结果。",
        "<b>真实文件</b>：python-pptx / 云端 writer 产出标准 .pptx，可在 PowerPoint / WPS 中继续编辑。",
        "<b>真实语音</b>：服务端 TTS 合成，服务不可用时回退浏览器本地语音并保持高亮同步。",
    ],
)

H1("二、功能清单")
B("AI 课件生成：需求分析 → 大纲 → 逐页内容 → 质检 → PPTX 排版；14 种内页版式（封面 / 导入 / 目标 / 概念 / 代码 / 运行结果 / 案例 / 对比 / 流程 / 易错 / 答案 / 小结 / 练习等）。")
B("历史课程管理：列表、重命名（同步重建 PPTX 封面）、删除、重新生成；全员共享同步。")
B("AI 老师讲解：逐页讲稿分段 + 元素 ref，课件上同步高亮；开始 / 暂停 / 继续 / 上页 / 下页 / 重讲本页 / 结束；语速 0.7~1.5x；语音开关（静音时高亮仍按语音时长推进）。")
B("网页演示：幻灯片自然入场 + 内容逐条 stagger 动画；自动播放（6 秒/页 + 进度条）；全屏演示（原生全屏失败自动降级整屏视图，Esc 退出）。")
B("暗黑模式：跟随系统 + 本地记忆 + 无闪烁初始化；应用外壳变暗、课件幻灯片保持浅色以保证投影效果。")
B("真实 PPTX 下载：PowerPoint / WPS 可打开编辑；导出不含网页动画（动画仅网页端）。")
B("品牌视觉：负空间 Logo（渐变幻灯片 + 镂空播放键 + 火花）、极光渐变与玻璃质感。")

H1("三、技术架构")
P("前端：Next.js 15 + React 19 + TypeScript + Tailwind CSS；静态导出（output: export）部署到 Qoder Sites。"
  "页面：首页（生成 + 历史）、预览页（缩略图 / 大预览 / 播放栏 / 全屏 / 讲解面板）。")
P("本地后端：FastAPI + python-pptx + SQLite（backend/），负责 AI 编排、PPTX 生成、讲稿与 TTS 缓存、持久化。")
P("云端后端：Qoder Sites Edge Function（frontend/functions/）+ 云数据库（decks / lectures 表）+ 云 Storage（PPTX 文件），"
  "与本地 FastAPI 同口径实现，前端通过 /functions/v1/app 同源调用。")
table(
    ["层", "技术", "职责"],
    [
        ["前端", "Next.js 15 / React 19 / Tailwind", "生成入口、预览、播放栏、全屏、讲解面板、暗黑模式"],
        ["本地后端", "FastAPI / python-pptx / SQLite", "AI 编排、PPTX、讲稿、TTS、持久化（开发 / 离线 / 私有化）"],
        ["云端后端", "Edge Function / 云 DB / 云 Storage", "生产环境同口径 API 与文件存储"],
        ["AI 服务", "OpenAI 兼容 LLM + DashScope TTS", "大纲 / 内容 / 讲稿生成、语音合成"],
    ],
    [2.5 * cm, 5.2 * cm, 9.3 * cm],
)

H1("四、AI 智能体流程")
H2("生成管线（约 30~90 秒）")
B("第一步 需求分析：解析主题、教学对象、教学目标，确定难度与版式倾向。")
B("第二步 大纲规划：产出封面、导入、目标、概念、代码、案例、练习、小结等结构化大纲。")
B("第三步 内容生成：逐页填充要点、代码、运行结果、对比表、流程、易错点等字段。")
B("第四步 质量检查：校验字段完整性、版式匹配与文案规范，不合格回修。")
B("第五步 PPTX 排版：python-pptx / 云端 writer 输出 16:9 真实 .pptx 并入库。")
H2("讲解管线")
B("按页生成讲稿，切分为带元素 ref 的段（title / point-i / code / output / note 等）。")
B("服务端 TTS 合成语音（按文本缓存）；前端按段播放并在课件上高亮对应元素。")
B("服务端语音不可用时自动回退浏览器 Web Speech API 本地中文语音，高亮仍按语音时长同步。")

H1("五、数据与访问模型")
P("无账户体系：所有访客以游客身份进入，前端不再生成按浏览器的匿名 ID。课程列表返回全部课程，"
  "重命名 / 删除不做归属校验，新建课程 owner 记为 guest；历史遗留课件同样对所有人可见，即「互相同步、不隔离」。")
table(
    ["表", "主要字段", "说明"],
    [
        ["decks", "id / owner_id / title / subtitle / audience / prompt / slide_count / slides_json / created_at / updated_at", "课程元数据 + 幻灯片 JSON"],
        ["lectures", "deck_id / slide_index / segments_json / created_at", "讲稿分段缓存"],
    ],
    [2.2 * cm, 9.3 * cm, 5.5 * cm],
)
A(Spacer(1, 6))

# =====================================================================
# 六、界面与交互
# =====================================================================
H1("六、界面与交互")
P("三张实机截图分别对应生成入口、课件预览与全屏演示；所有交互均在浏览器内完成，无需安装客户端。")
A(Spacer(1, 6))
figure_row(
    [
        "<b>首页</b>：极光渐变背景自页面顶端连续铺开（无硬分界），居中生成输入框与示例提示，"
        "下方为全员共享的历史课程列表，可直接进入预览、重命名或删除。",
    ],
    "home.png", "图 1　首页：课程描述输入 + 共享历史课程", 6.6, side="right",
)
figure_row(
    [
        "<b>预览页</b>：左侧缩略图切换、中间 16:9 大预览、底部播放栏（自动播放 / 上一页 / 页码 + 进度条 / 下一页 / 全屏），"
        "右侧为课程信息与「AI 老师讲解」入口；讲解时正在讲述的元素出现同步高亮框。",
    ],
    "preview.png", "图 2　预览页：播放栏与 AI 老师讲解面板", 7.4, side="left",
)
figure_row(
    [
        "<b>全屏演示</b>：深色背景 + 居中大幻灯片 + 底部控制栏；原生全屏被环境拒绝时自动降级为整屏覆盖视图，"
        "按 Esc 或点击退出按钮返回。",
    ],
    "fullscreen.png", "图 3　全屏演示模式", 7.4, side="right",
)
A(Spacer(1, 4))

# =====================================================================
# 七、使用说明
# =====================================================================
H1("七、使用说明（面向使用者）")
B("第一步 打开首页（在线链接或本地 http://localhost:3000），在输入框描述课程，例如「制作一节 Python print() 入门课，适合零基础学生」，可点击示例快速填充。")
B("第二步 点击「生成 PPT」，等待 30~90 秒；期间显示分析 / 大纲 / 内容 / 排版进度。未配置密钥时会明确提示「AI 尚未配置」，不会产出假结果。")
B("第三步 生成完成自动进入预览页：左侧缩略图或 ←/→ 键翻页；底部播放栏可「自动播放」（6 秒/页，带进度条）或「全屏」进入演示模式，Esc 退出。")
B("第四步 点击「AI 老师讲解」：AI 逐页讲课，课件上正在讲的内容出现同步高亮；面板可暂停 / 继续 / 上页 / 下页 / 重讲本页 / 结束，调节语速 0.7~1.5x，或关闭语音（静音时高亮仍推进）。")
B("第五步 点击「下载 PPT」获取真实 .pptx，用 PowerPoint / WPS 打开继续编辑；不满意可「重新生成」。")
B("第六步 历史课程在首页共享可见，可重命名（同步更新 PPTX 封面）或删除；右上角切换暗黑模式，偏好自动记忆。")
P("开发者运行与部署说明见第十二章；接口清单见第十三章。", "small")
A(Spacer(1, 6))

# =====================================================================
# 八、科学性与先进性
# =====================================================================
H1("八、作品的科学性与先进性")
callout(
    "核心结论",
    ["与现有技术相比，本作品在<b>教学结构化生成</b>、<b>元素级讲解同步</b>与<b>可编辑交付</b>三个方面具有突出的实质性技术特点，"
     "并在备课效率、课件完整性与部署成本上取得显著进步。"],
)

H2("8.1 科学性依据")
P("（1）多媒体学习认知理论。版式与讲解设计遵循 Mayer 多媒体学习认知理论的双通道、有限容量与主动加工假设[1]："
  "每页只承载一个教学意图、文字与图形 / 代码分通道呈现、控制单页信息量；讲解高亮运用「信号原则」（signaling），"
  "在语音讲到某要素时以高亮框引导视觉注意，降低外在认知负荷。")
P("（2）教学设计结构化。生成大纲映射经典教学环节（情境导入 → 学习目标 → 概念讲解 → 案例 / 代码 → 运行结果 → 易错对比 → 课堂练习 → 小结），"
  "与 ADDIE 设计流程和 Bloom 认知层级（记忆 / 理解 / 应用 / 分析）对应，保证课件具备完整教学闭环而非素材堆砌。")
P("（3）可控生成与幻觉抑制。采用多阶段智能体管线并设独立质检环节[4][5]：先结构化大纲约束内容边界，再逐页填充，"
  "最后校验字段完整性、版式匹配与文案规范，不合格回修；相比单轮端到端生成，显著降低内容漂移与幻觉风险，提高可复现性。")
P("（4）跨模态细粒度对齐。讲稿被切分为带元素 ref 的段，与幻灯片 DOM 元素一一对应，实现「语音—文本—视觉」三模态在元素级的时间同步；"
  "该 grounding 机制是本作品区别于普通「配音 PPT」的关键科学设计。")

H2("8.2 与现有技术的对比分析（实质性技术特点）")
table(
    ["维度", "传统手工 PPT", "模板套用工具", "通用 AI PPT 产品", "本作品"],
    [
        ["内容生产", "人工撰写，2~4 小时/节", "人工填模板", "单轮 LLM 一次性生成", "多阶段智能体 + 独立质检回修"],
        ["输出格式", "pptx", "pptx", "多为网页 / 图片 / PDF，编辑受限", "真实可编辑 OOXML .pptx"],
        ["教学结构", "依赖个人经验", "固定模板", "通用排版，教学性弱", "14 种教学版式 + 学科主题推断"],
        ["讲解能力", "无", "无", "少数整体配音", "分段 TTS + 元素级同步高亮"],
        ["部署形态", "本地办公软件", "SaaS", "SaaS，按次订阅", "静态前端 + 边缘函数，可私有化"],
        ["协作共享", "文件拷贝传递", "云文档", "账户隔离", "全员游客共享，校本资源库沉淀"],
        ["边际成本", "人力时间", "订阅费", "按次 / 按积分", "按 token 计，缓存复用趋近于零"],
    ],
    [2.1 * cm, 3.1 * cm, 2.9 * cm, 3.5 * cm, 4.4 * cm],
    highlight_col=4,
)

H2("8.3 突出的实质性技术特点")
B("元素级 grounding 的讲解—高亮同步：讲稿段携带元素 ref，前端按语音时长在课件上精确高亮对应要素，实现细粒度跨模态对齐（现有产品多为整页切换或无高亮）。")
B("多阶段生成 + 自动质检回修：大纲约束 → 逐页填充 → 质检回修的可控管线，提升内容可靠性与教学完整性。")
B("直接产出可编辑 OOXML：以 python-pptx / 云端 writer 写真实 .pptx（非渲染图片 / HTML），保留二次编辑与教研复用能力。")
B("无服务器同源架构：静态导出前端 + Edge Function + 云 DB / Storage，密钥仅存服务端 Secrets，前端零密钥暴露；同源调用避免跨域泄露。")
B("零门槛共享数据模型：全员游客、课程全局共享，天然形成校本 / 区域课件资源库，无需注册与权限配置。")

H2("8.4 显著进步")
B("效率：单节课件从数小时人工降至约 1 分钟生成 + 少量微调，数量级提升。")
B("质量：结构化教学环节 + 质检，使 AI 课件首次具备「可直接上课」的完整性，而非草稿。")
B("体验：语音与视觉元素级同步 + 网页动画 / 全屏演示，降低认知负荷、贴近真实课堂讲授。")
B("成本与可及性：serverless 按量计费 + 讲稿 / 语音缓存，边际成本极低；可私有化部署满足校内数据不出域。")

H1("九、技术特点与优势小结")
B("真实三要素：真实 AI、真实 PPTX、真实 TTS，杜绝演示型假数据。")
B("教学性优先：14 版式 + 学科主题推断（code / math / physics / history / general），封面 motif 随学科变化。")
B("工程成熟：TypeScript 全栈类型约束、输入校验（prompt 2~500 / 重命名 1~60 / id 限长 / 请求体 64KB）、错误码体系、缓存与回退。")
B("体验完整：暗黑模式、入场 / stagger 动画、自动播放进度、全屏降级兜底、讲解语速 / 静音控制。")
B("开放不锁定：OpenAI 兼容接口可替换任意模型（含国产模型），PPTX 开放格式，SQLite / Postgres 双实现可迁移。")
A(Spacer(1, 6))

# =====================================================================
# 十、适用范围与推广前景
# =====================================================================
H1("十、适用范围与推广前景（技术性说明）")
H2("适用范围")
B("学段：K12 信息科技 / 数学 / 物理 / 历史等学科、高校与职教编程 / 公共课、师范生教学技能实训、教培机构教研。")
B("场景：课堂投影讲授、翻转课堂预习、说课 / 教学比赛准备、教研组共享备课、校本课件资源库建设。")
B("环境：在线 SaaS 直接使用；或校内私有化（FastAPI + SQLite 单机即可运行），满足数据不出域与离线机房条件。")
H2("推广前景的技术支撑")
B("低边际成本扩张：静态前端 CDN 分发 + 边缘函数按量计费 + 讲稿 / 语音按文本缓存，用户增长不带来线性成本增长。")
B("低接入摩擦：全员游客零注册；一句话输入；示例提示降低首次使用门槛，利于规模化推广。")
B("模型可替换：OpenAI 兼容协议适配 DeepSeek / 通义 / OpenAI / Moonshot 等，可随国产模型与降价持续优化成本与合规。")
B("资源沉淀效应：共享数据模型使每新增一所学校即扩充区域资源库，形成网络效应与复用价值。")
B("格式开放：输出标准 .pptx 与 JSON 双形态，可与现有教研系统、资源平台对接，不形成厂商锁定。")

# =====================================================================
# 十一、市场分析与经济效益预测
# =====================================================================
H1("十一、市场分析与经济效益预测")
H2("11.1 市场空间")
P("政策面：《教育信息化 2.0 行动计划》《新一代人工智能发展规划》持续推动 AI 赋能教学与教师数字素养提升[12][14]。"
  "需求面：据教育部《2023 年全国教育事业发展统计公报》，全国各级各类专任教师约 1891 万人[13]，备课为高频刚性负担；"
  "师范生与教培机构另构成增量人群。以信息化教学活跃教师占 10% 估，可服务人群（SAM）约 189 万人。")
H2("11.2 竞争与定位")
P("通用 AI PPT 产品偏商务演示、按次收费且输出编辑受限；模板工具不含内容生成；手工 PPT 时间成本高。"
  "本作品定位「教学专用 + 真实可编辑 + 讲解同步 + 共享资源库」，以教学完整性与零门槛协作形成差异化。")
H2("11.3 经济效益预测（基于假设的模型，非实际经营数据）")
callout(
    "模型假设（预测前提，非实际经营数据）",
    [
        "定价：个人订阅 199 元/人/年；校版按教师数 99 元/人/年，混合 ARPU 取 199 元。",
        "变动成本：单次生成 LLM + TTS 约 0.2 元；人均年生成 60 次，约 12 元/人/年。",
        "固定成本：云资源与运维 Y1 / Y2 / Y3 分别 2 / 6 / 15 万元。",
        "付费教师数：Y1 / Y2 / Y3 分别 0.3 / 1.5 / 5 万人。",
    ],
    tone="gray",
)
kpi_cards([
    ("第 1 年订阅收入", "59.7 万元", "付费教师 3,000 人"),
    ("第 2 年订阅收入", "298.5 万元", "付费教师 15,000 人"),
    ("第 3 年订阅收入", "995.0 万元", "付费教师 50,000 人"),
])
table(
    ["指标", "第 1 年", "第 2 年", "第 3 年"],
    [
        ["付费教师数（人）", "3,000", "15,000", "50,000"],
        ["订阅收入（万元）", "59.7", "298.5", "995.0"],
        ["变动成本（万元）", "3.6", "18.0", "60.0"],
        ["固定成本（万元）", "2.0", "6.0", "15.0"],
        ["毛利（万元）", "54.1", "274.5", "920.0"],
        ["毛利率", "90.6%", "92.0%", "92.5%"],
    ],
    [5.4 * cm, 3.8 * cm, 3.8 * cm, 4.0 * cm],
)
P("敏感性：若 ARPU 降至 99 元或付费数减半，第 3 年收入约 249~497 万元，仍覆盖成本；主要风险为模型价格波动与获客速度，"
  "可通过缓存复用、国产模型替换与校版打包对冲。")
H2("11.4 社会效益")
P("按每节课节省备课 2 小时、每周 5 节估算，单教师每周释放约 10 小时；规模化后可显著缓解教师负担、"
  "促进优质课件在区域 / 校际共享，缩小数字教学资源差距，具备明确公益与教育公平价值。")
A(Spacer(1, 6))

# =====================================================================
# 十二 ~ 十六
# =====================================================================
H1("十二、运行说明（面向开发者）")
P("在线访问（已部署）：https://zhike-ppt-gtsvu5458fb.qoder.zone")
H2("本地运行")
codebox([
    "1) cd backend && copy .env.example .env，编辑 .env 填 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL（OpenAI 兼容接口）",
    "2) cd backend && pip install -r requirements.txt && uvicorn app.main:app --host 0.0.0.0 --port 8000",
    "3) cd frontend && npm install && npm run dev，打开 http://localhost:3000",
])
P("健康检查 http://localhost:8000/api/health 的 ai_configured 为 true 即配置成功；未配置时网站明确提示「AI 尚未配置」。")
H2("云端构建与发布")
codebox([
    "MSYS2_ENV_CONV_EXCL='*' BUILD_TARGET=export NEXT_PUBLIC_API_URL=/functions/v1/app npx next build",
])
P("产物 frontend/out/ 经 Qoder Sites 准备 / 发布上线；密钥仅通过站点 Secrets 注入 LLM_API_KEY。")

H1("十三、API 一览")
table(
    ["方法", "路径", "说明"],
    [
        ["GET", "/api/health", "健康检查与 AI 配置状态"],
        ["POST", "/api/generate", "{prompt} → 生成课件并入库，返回幻灯片 JSON"],
        ["GET", "/api/decks", "全部历史课程列表（全员共享）"],
        ["GET", "/api/decks/{id}", "获取课件数据（预览用）"],
        ["PATCH", "/api/decks/{id}", "{title} 重命名（同步重建 PPTX 封面）"],
        ["DELETE", "/api/decks/{id}", "删除课程记录及关联文件"],
        ["GET", "/api/decks/{id}/download", "下载 PPTX 文件"],
        ["POST", "/api/decks/{id}/lecture", "{slide_index} → 该页讲稿（分段 + 元素 ref，缓存）"],
        ["POST", "/api/tts", "{text} → 合成语音 WAV（按文本缓存）"],
    ],
    [1.8 * cm, 5.6 * cm, 9.6 * cm],
)

H1("十四、目录结构")
codebox([
    "tz/",
    "├── frontend/   app 页面 · components 组件 · lib 客户端库 · functions 云端 Edge Function · out 导出产物",
    "├── backend/    app FastAPI · tests · requirements.txt · .env.example",
    "├── dev/        schema.sql（云数据库表结构）",
    "└── README.md / 运行说明.md",
])

H1("十五、安全与配置")
B("AI 密钥只存在于后端环境变量 / 站点 Secrets，绝不进入前端代码、构建产物或聊天。")
B("交付 zip 已排除 .env、node_modules、.next、out、数据库与二进制缓存，仅含源码与说明。")
B("输入校验：prompt 2~500 字符、重命名 1~60 字符、deck id 字母数字限长；请求体限 64KB。")
B("CORS 与同源调用：云端前端经 /functions/v1/app 同源访问，避免跨域泄露。")

H1("十六、验证与已知限制")
B("已验证：本地端到端真实生成（15 页课件）、历史共享（陌生 uid 可见全部课程）、讲解高亮、自动播放推进、全屏进入 / 退出、暗黑切换与持久化、导出包含动画 CSS 与播放栏、线上健康检查 ai_configured=true。")
B("已知限制：云端 LLM_API_KEY 若失效会导致生成 / 语音报鉴权错误，需在站点 Settings 重新填入有效值；原生全屏在部分受限环境自动降级为整屏视图（功能等价）。")
B("PPTX 导出为静态排版，不含网页端动画（按需求约定）。")
B("市场与效益数字为基于公开统计与明确假设的预测模型，仅用于论证推广前景，非实际经营数据。")

A(PageBreak())

# =====================================================================
# 参考文献
# =====================================================================
H1("参考文献")
refs = [
    "[1] Mayer R E. Multimedia Learning[M]. 2nd ed. Cambridge: Cambridge University Press, 2009.",
    "[2] Vaswani A, Shazeer N, Parmar N, et al. Attention Is All You Need[C]//Advances in Neural Information Processing Systems (NeurIPS). 2017.",
    "[3] Brown T, Mann B, Ryder N, et al. Language Models are Few-Shot Learners[C]//NeurIPS. 2020.",
    "[4] Yao S, Zhao J, Yu D, et al. ReAct: Synergizing Reasoning and Acting in Language Models[C]//International Conference on Learning Representations (ICLR). 2023.",
    "[5] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]//NeurIPS. 2020.",
    "[6] Du Z, Chen Q, Zhang S, et al. CosyVoice: A Scalable Multilingual Zero-shot Text-to-speech Synthesizer Based on Supervised Semantic Tokens[J]. arXiv preprint arXiv:2407.05407, 2024.",
    "[7] python-pptx Documentation[EB/OL]. https://python-pptx.readthedocs.io/.",
    "[8] FastAPI Documentation[EB/OL]. https://fastapi.tiangolo.com/.",
    "[9] Next.js Documentation[EB/OL]. https://nextjs.org/docs.",
    "[10] OpenAI API Reference[EB/OL]. https://platform.openai.com/docs/api-reference.",
    "[11] 阿里云百炼 / DashScope 模型服务文档（Qwen-TTS、CosyVoice 语音合成）[EB/OL]. https://help.aliyun.com/zh/model-studio/.",
    "[12] 教育部. 教育信息化 2.0 行动计划[Z]. 教技〔2018〕6 号, 2018.",
    "[13] 教育部. 2023 年全国教育事业发展统计公报[Z]. 2024.",
    "[14] 国务院. 新一代人工智能发展规划[Z]. 国发〔2017〕35 号, 2017.",
]
for r in refs:
    P(r, "ref")

# =====================================================================
# 构建
# =====================================================================
doc = ZKDocTemplate(
    OUT,
    pagesize=A4,
    leftMargin=MARGIN,
    rightMargin=MARGIN,
    topMargin=2.4 * cm,
    bottomMargin=2.0 * cm,
    title="智课 PPT · 智能体应用说明文档",
    author="智课 PPT",
)
cover_frame = Frame(
    2.4 * cm, 2.6 * cm, PAGE_W - 4.8 * cm, PAGE_H - 9.6 * cm,
    id="cover", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
)
content_frame = Frame(
    MARGIN, 2.0 * cm, CW, PAGE_H - 4.4 * cm,
    id="content", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
)
doc.addPageTemplates([
    PageTemplate(id="cover", frames=[cover_frame], onPage=draw_cover),
    PageTemplate(id="content", frames=[content_frame], onPage=draw_header),
])
doc.multiBuild(story, canvasmaker=NumberedCanvas)
print("pdf:", OUT, os.path.getsize(OUT), "bytes")
