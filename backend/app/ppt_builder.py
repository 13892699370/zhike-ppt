"""将课件 JSON 渲染为 16:9 PPTX，统一视觉风格，防止文字溢出。"""

import math
import re
from pathlib import Path
from typing import List, Optional

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from .schemas import DeckContent, Slide

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)

BRAND = RGBColor(0x4F, 0x46, 0xE5)
BRAND_DARK = RGBColor(0x37, 0x30, 0xA3)
VIOLET = RGBColor(0x7C, 0x3A, 0xED)
INK = RGBColor(0x1E, 0x29, 0x3B)
BODY = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
LIGHT = RGBColor(0xF8, 0xFA, 0xFC)
LINE = RGBColor(0xE2, 0xE8, 0xF0)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BRAND_50 = RGBColor(0xEE, 0xF2, 0xFF)
BRAND_100 = RGBColor(0xE0, 0xE7, 0xFF)
CODE_BG = RGBColor(0x0F, 0x17, 0x2A)
CODE_HEAD = RGBColor(0x1E, 0x29, 0x3B)
CODE_TEXT = RGBColor(0xE2, 0xE8, 0xF0)
CODE_COMMENT = RGBColor(0x64, 0x74, 0x8B)
CODE_STRING = RGBColor(0xFB, 0xBF, 0x24)
CODE_KEYWORD = RGBColor(0xC0, 0x84, 0xFC)
CODE_NUMBER = RGBColor(0x34, 0xD3, 0x99)
GREEN_BG = RGBColor(0xEC, 0xFD, 0xF5)
GREEN_BORDER = RGBColor(0xA7, 0xF3, 0xD0)
GREEN_TEXT = RGBColor(0x06, 0x5F, 0x46)
AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
AMBER_BORDER = RGBColor(0xFD, 0xE6, 0x8A)
AMBER_TEXT = RGBColor(0x92, 0x40, 0x0E)
RED_BG = RGBColor(0xFE, 0xF2, 0xF2)
RED_BORDER = RGBColor(0xFE, 0xCA, 0xCA)
RED_TEXT = RGBColor(0xB9, 0x1C, 0x1C)

FONT_CN = "Microsoft YaHei"
FONT_CODE = "Consolas"

KEYWORDS = {
    "def", "return", "if", "else", "elif", "for", "while", "import", "from",
    "class", "True", "False", "None", "in", "not", "and", "or", "with", "as",
    "try", "except", "finally", "lambda", "pass", "break", "continue", "print",
    "input", "range", "len", "int", "str", "float", "list", "dict", "set",
}
TOKEN_RE = re.compile(
    r"(#[^\n]*|\"[^\"]*\"|'[^']*'|\b[A-Za-z_][A-Za-z_0-9]*\b|\b\d+(?:\.\d+)?\b)"
)

# 封面学科主题：深色背景 + 主题强调色 + 右侧视觉母题
COVER_THEMES = {
    "code": {"bg": RGBColor(0x0B, 0x12, 0x20), "accent": RGBColor(0x22, 0xD3, 0xEE),
             "soft": RGBColor(0x16, 0x23, 0x3A), "text": RGBColor(0x9F, 0xB3, 0xC8)},
    "math": {"bg": RGBColor(0x0C, 0x1A, 0x24), "accent": RGBColor(0x38, 0xBD, 0xF8),
             "soft": RGBColor(0x12, 0x28, 0x36), "text": RGBColor(0x9F, 0xB8, 0xC8)},
    "physics": {"bg": RGBColor(0x12, 0x10, 0x2A), "accent": RGBColor(0xFB, 0xBF, 0x24),
                "soft": RGBColor(0x1D, 0x1A, 0x3A), "text": RGBColor(0xB0, 0xAC, 0xC8)},
    "history": {"bg": RGBColor(0x1C, 0x19, 0x17), "accent": RGBColor(0xD6, 0xB9, 0x8C),
                "soft": RGBColor(0x2A, 0x25, 0x22), "text": RGBColor(0xB8, 0xAE, 0xA2)},
    "general": {"bg": RGBColor(0x0F, 0x17, 0x2A), "accent": RGBColor(0x81, 0x8C, 0xF8),
                "soft": RGBColor(0x1A, 0x24, 0x3C), "text": RGBColor(0xA5, 0xB0, 0xC8)},
}


def infer_theme(deck_title: str, slide: Slide) -> str:
    if slide.theme:
        return slide.theme
    t = (deck_title + " " + (slide.category or "")).lower()
    if any(k in t for k in ("python", "code", "编程", "代码", "程序", "java", "c++", "函数调用")):
        return "code"
    if any(k in t for k in ("数学", "函数", "方程", "几何", "代数", "概率")):
        return "math"
    if any(k in t for k in ("物理", "化学", "力学", "电路", "科学", "能量")):
        return "physics"
    if any(k in t for k in ("历史", "朝代", "文明", "战争", "古代")):
        return "history"
    return "general"


def _text_width_em(text: str) -> float:
    """估算文本宽度（em 数）：CJK 记 1，ASCII 记 0.55。"""
    w = 0.0
    for ch in text:
        w += 1.0 if ord(ch) > 0x2E7F else 0.55
    return w


def _clip(text: str, limit: int) -> str:
    """超长时截断并保留省略号，避免下载的课件出现无提示的半句话。"""
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _fit_font_size(
    text: str, box_w_in: float, box_h_in: float, base: float, minimum: float,
    line_spacing: float = 1.3,
) -> float:
    size = base
    while size > minimum:
        chars_per_line = max(1.0, box_w_in * 72 / size)
        lines = 0
        for seg in text.split("\n"):
            lines += max(1, math.ceil(_text_width_em(seg) / chars_per_line))
        if lines * size * line_spacing / 72 <= box_h_in:
            return size
        size -= 0.5
    return minimum


def _add_rect(slide, x, y, w, h, fill, line_color=None, rounded=False, radius=0.08):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    sp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        try:
            sp.adjustments[0] = radius
        except (IndexError, ValueError):
            pass
    if fill is None:
        sp.fill.background()
    else:
        sp.fill.solid()
        sp.fill.fore_color.rgb = fill
    if line_color is None:
        sp.line.fill.background()
    else:
        sp.line.color.rgb = line_color
        sp.line.width = Pt(1)
    sp.shadow.inherit = False
    return sp


def _add_text(
    slide, x, y, w, h, text, size, color, bold=False, font=FONT_CN,
    align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.25,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Emu(0)
    tf.margin_top = tf.margin_bottom = Emu(0)
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        run = p.add_run()
        run.text = ln
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
        run.font.name = font
        run.font._rPr.set("lang", "zh-CN")
        ea = run.font._rPr.makeelement(
            "{http://schemas.openxmlformats.org/drawingml/2006/main}ea", {}
        )
        ea.set("typeface", font)
        run.font._rPr.append(ea)
    return tb


def _code_runs(slide, x, y, w, h, code: str, size: float, light: bool = False):
    if light:
        c_default, c_comment, c_string, c_keyword, c_number = (
            GREEN_TEXT, MUTED, RGBColor(0xB4, 0x53, 0x09),
            RGBColor(0x6D, 0x28, 0xD9), RGBColor(0x04, 0x78, 0x57),
        )
    else:
        c_default, c_comment, c_string, c_keyword, c_number = (
            CODE_TEXT, CODE_COMMENT, CODE_STRING, CODE_KEYWORD, CODE_NUMBER,
        )
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = False
    tf.margin_left = tf.margin_right = Emu(0)
    tf.margin_top = tf.margin_bottom = Emu(0)
    for i, ln in enumerate(code.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = 1.25
        pos = 0
        for m in TOKEN_RE.finditer(ln):
            if m.start() > pos:
                _run(p, ln[pos : m.start()], size, c_default)
            tok = m.group(0)
            if tok.startswith("#"):
                color = c_comment
            elif tok[0] in "\"'":
                color = c_string
            elif tok in KEYWORDS:
                color = c_keyword
            elif tok[0].isdigit():
                color = c_number
            else:
                color = c_default
            _run(p, tok, size, color)
            pos = m.end()
        if pos < len(ln):
            _run(p, ln[pos:], size, c_default)
        if not ln:
            _run(p, " ", size, c_default)
    return tb


def _run(p, text, size, color):
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.name = FONT_CODE
    r.font.color.rgb = color


def _header(slide, title: str, page: int, total: int, deck_title: str):
    _add_text(slide, 0.55, 0.32, 6, 0.3, "智课 PPT", 10.5, BRAND, bold=True)
    t_size = _fit_font_size(title, 12.2, 0.75, 28, 20, line_spacing=1.15)
    _add_text(slide, 0.55, 0.62, 12.2, 0.8, title, t_size, INK, bold=True, line_spacing=1.15)
    _add_rect(slide, 0.57, 1.42, 1.0, 0.055, BRAND, rounded=True, radius=0.5)
    _add_text(slide, 0.55, 7.08, 8, 0.3, _clip(deck_title, 40), 9, MUTED)
    _add_text(slide, 11.8, 7.08, 1.0, 0.3, f"{page} / {total}", 9, MUTED, align=PP_ALIGN.RIGHT)


def _label(slide, x, y, text, color=BRAND):
    _add_text(slide, x, y, 4, 0.28, text, 11, color, bold=True)


def _outline_shape(slide, shape_type, x, y, w, h, color, width=1.5, rotation=0):
    sp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    sp.fill.background()
    sp.line.color.rgb = color
    sp.line.width = Pt(width)
    sp.shadow.inherit = False
    if rotation:
        sp.rotation = rotation
    return sp


def _cover_motif(slide, theme: str, pal: dict):
    """右侧学科视觉母题：不用图标堆砌，用学科语言本身。"""
    accent, soft = pal["accent"], pal["soft"]
    if theme == "code":
        _add_rect(slide, 8.55, 1.35, 4.2, 3.5, soft, rounded=True, radius=0.05)
        _add_rect(slide, 8.55, 1.35, 4.2, 0.4, RGBColor(0x1E, 0x29, 0x3B), rounded=True, radius=0.05)
        _add_rect(slide, 8.55, 1.55, 4.2, 0.2, RGBColor(0x1E, 0x29, 0x3B))
        for i, c in enumerate([RGBColor(0xFB, 0x71, 0x85), RGBColor(0xFB, 0xBF, 0x24), RGBColor(0x34, 0xD3, 0x99)]):
            d = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(8.78 + i * 0.24), Inches(1.48), Inches(0.13), Inches(0.13))
            d.fill.solid(); d.fill.fore_color.rgb = c; d.line.fill.background(); d.shadow.inherit = False
        wm = 'print("Hello, class!")\n\nname = "同学"\nprint("你好,", name)\n\n# 输出：\n# Hello, class!\n# 你好, 同学'
        _code_runs(slide, 8.85, 1.95, 3.7, 2.7, wm, 12)
        _add_text(slide, 8.7, 5.2, 4.0, 1.2, "{ }", 60, RGBColor(0x1E, 0x3A, 0x52), bold=True, font=FONT_CODE)
        _add_rect(slide, 8.55, 5.15, 2.6, 0.06, accent, rounded=True, radius=0.5)
    elif theme == "math":
        _outline_shape(slide, MSO_SHAPE.OVAL, 9.0, 1.5, 3.4, 3.4, accent, 1.5)
        _outline_shape(slide, MSO_SHAPE.ISOSCELES_TRIANGLE, 9.5, 2.2, 2.6, 2.4, RGBColor(0x34, 0xD3, 0x99), 1.5)
        for gx in range(4):
            _add_rect(slide, 8.7 + gx * 1.1, 5.3, 0.02, 1.3, RGBColor(0x1B, 0x33, 0x42))
        for gy in range(3):
            _add_rect(slide, 8.7, 5.3 + gy * 0.65, 3.32, 0.02, RGBColor(0x1B, 0x33, 0x42))
        _add_text(slide, 8.75, 5.5, 3.4, 1.0, "∑  π  √  ∞", 24, accent, font=FONT_CODE)
    elif theme == "physics":
        cx, cy = 10.6, 3.3
        for rot in (0, 60, 120):
            _outline_shape(slide, MSO_SHAPE.OVAL, cx - 1.9, cy - 0.75, 3.8, 1.5, accent, 1.2, rotation=rot)
        n = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - 0.16), Inches(cy - 0.16), Inches(0.32), Inches(0.32))
        n.fill.solid(); n.fill.fore_color.rgb = accent; n.line.fill.background(); n.shadow.inherit = False
        for i, (dx, dy) in enumerate([(1.6, -0.5), (-1.7, 0.4), (0.4, 1.1)]):
            e = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx + dx), Inches(cy + dy), Inches(0.14), Inches(0.14))
            e.fill.solid(); e.fill.fore_color.rgb = RGBColor(0xE2, 0xE8, 0xF0); e.line.fill.background(); e.shadow.inherit = False
        _add_text(slide, 8.8, 5.4, 3.6, 0.9, "E = mc²", 26, RGBColor(0x6B, 0x64, 0x94), font=FONT_CODE)
    elif theme == "history":
        _add_rect(slide, 10.55, 1.3, 0.035, 4.9, accent)
        for i in range(4):
            y = 1.55 + i * 1.25
            d = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.44), Inches(y), Inches(0.26), Inches(0.26))
            d.fill.solid(); d.fill.fore_color.rgb = accent; d.line.fill.background(); d.shadow.inherit = False
            _add_rect(slide, 10.95, y - 0.12, 1.75, 0.62, soft, rounded=True, radius=0.12)
            _add_rect(slide, 8.6, y + 0.02, 1.5, 0.02, RGBColor(0x3A, 0x33, 0x2E))
        _add_text(slide, 8.6, 5.6, 3.9, 0.8, "以史为鉴", 22, RGBColor(0x6B, 0x60, 0x55), bold=True)
    else:
        for i, r in enumerate((3.6, 2.7, 1.8)):
            _outline_shape(slide, MSO_SHAPE.OVAL, 10.6 - r / 2, 3.3 - r / 2, r, r,
                           accent if i == 2 else RGBColor(0x2A, 0x36, 0x54), 1.2)
        d = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.45), Inches(3.15), Inches(0.3), Inches(0.3))
        d.fill.solid(); d.fill.fore_color.rgb = accent; d.line.fill.background(); d.shadow.inherit = False
        _add_rect(slide, 8.7, 5.5, 3.8, 0.06, RGBColor(0x2A, 0x36, 0x54), rounded=True, radius=0.5)


def _render_cover(slide, s: Slide, deck: DeckContent):
    theme = infer_theme(deck.title, s)
    pal = COVER_THEMES[theme]
    _add_rect(slide, 0, 0, 13.333, 7.5, pal["bg"])
    _add_rect(slide, 0, 7.34, 13.333, 0.16, pal["accent"])
    _cover_motif(slide, theme, pal)

    _add_text(slide, 0.85, 0.62, 7, 0.32, "智课 PPT · AI 教学课件", 12, pal["text"], bold=True)

    chips = [c for c in (s.category, s.level) if c]
    x = 0.85
    for c in chips:
        w = max(1.2, _text_width_em(c) * 0.185 + 0.5)
        _add_rect(slide, x, 1.42, w, 0.46, pal["soft"], line_color=pal["accent"], rounded=True, radius=0.5)
        _add_text(slide, x, 1.42, w, 0.46, c, 12, pal["accent"], align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        x += w + 0.22

    if s.en_title:
        _add_text(slide, 0.87, 2.16, 7.3, 0.34, s.en_title.upper(), 12, pal["accent"], bold=True, font=FONT_CODE)

    title = s.title or deck.title
    t_size = _fit_font_size(title, 7.4, 2.0, 42, 26, line_spacing=1.18)
    _add_text(slide, 0.85, 2.62, 7.4, 2.0, title, t_size, WHITE, bold=True, line_spacing=1.18)

    tagline = s.tagline or s.subtitle or deck.subtitle or ""
    if tagline:
        g_size = _fit_font_size(tagline, 7.2, 1.0, 16, 12)
        _add_text(slide, 0.85, 4.85, 7.2, 1.0, tagline, g_size, pal["text"], line_spacing=1.35)

    _add_rect(slide, 0.87, 6.35, 0.5, 0.045, pal["accent"], rounded=True, radius=0.5)
    _add_text(slide, 0.85, 6.6, 7.2, 0.35, f"教学对象 · {deck.audience}", 12, pal["text"])


def _render_bullets(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    points = s.points[:5]
    if not points:
        return
    top, bottom = 1.85, 6.85
    note_h = 0.75 if s.note else 0
    avail = bottom - top - note_h - (0.15 if s.note else 0)
    row_gap = 0.22
    n = len(points)
    row_h = (avail - row_gap * (n - 1)) / n

    y = top
    for i, p in enumerate(points):
        size = _fit_font_size(p.text, 11.2, row_h, 19, 13)
        _add_rect(slide, 0.57, y + 0.04, 0.42, 0.42, BRAND_100, rounded=True, radius=0.25)
        _add_text(slide, 0.57, y + 0.04, 0.42, 0.42, str(i + 1), 14, BRAND_DARK, bold=True,
                  align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        _add_text(slide, 1.25, y, 11.4, row_h, p.text, size,
                  BRAND_DARK if p.highlight else BODY, bold=p.highlight,
                  anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.25)
        y += row_h + row_gap

    if s.note:
        note = _clip(s.note, 100)
        _add_rect(slide, 0.55, bottom - note_h, 12.25, note_h, LIGHT, rounded=True, radius=0.15)
        n_size = _fit_font_size(note, 11.7, note_h - 0.2, 13, 10)
        _add_text(slide, 0.85, bottom - note_h + 0.1, 11.7, note_h - 0.2, note, n_size, MUTED,
                  anchor=MSO_ANCHOR.MIDDLE)


def _note_strip(slide, s: Slide, bottom=6.85, h=0.75, bg=LIGHT, border=None, color=MUTED):
    if not s.note:
        return 0
    note = _clip(s.note, 110)
    _add_rect(slide, 0.55, bottom - h, 12.25, h, bg, line_color=border, rounded=True, radius=0.15)
    n_size = _fit_font_size(note, 11.7, h - 0.2, 13, 10)
    _add_text(slide, 0.85, bottom - h + 0.1, 11.7, h - 0.2, note, n_size, color, anchor=MSO_ANCHOR.MIDDLE)
    return h


def _render_intro(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    top, bottom = 1.85, 6.85
    note_h = 0.75 if s.note else 0
    y = top
    if s.scenario:
        sc = _clip(s.scenario, 160)
        sc_h = 1.7
        _add_rect(slide, 0.55, y, 12.25, sc_h, BRAND_50, line_color=BRAND_100, rounded=True, radius=0.1)
        _add_rect(slide, 0.55, y, 0.09, sc_h, BRAND)
        _label(slide, 0.95, y + 0.16, "情境导入")
        size = _fit_font_size(sc, 11.3, sc_h - 0.6, 16, 12)
        _add_text(slide, 0.95, y + 0.5, 11.3, sc_h - 0.62, sc, size, BODY, line_spacing=1.35)
        y += sc_h + 0.3
    pts = s.points[:3]
    remain = bottom - note_h - (0.15 if s.note else 0) - y
    if pts and remain > 0.4:
        row_h = min(1.0, (remain - 0.18 * (len(pts) - 1)) / len(pts))
        for i, p in enumerate(pts):
            size = _fit_font_size(p.text, 11.3, row_h, 16, 12)
            d = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.62), Inches(y + row_h / 2 - 0.07), Inches(0.14), Inches(0.14))
            d.fill.solid(); d.fill.fore_color.rgb = BRAND; d.line.fill.background(); d.shadow.inherit = False
            _add_text(slide, 1.0, y, 11.5, row_h, p.text, size, BODY, anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.3)
            y += row_h + 0.18
    _note_strip(slide, s, bottom, note_h or 0.75)


def _render_objectives(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    points = s.points[:4]
    top, bottom = 1.95, 6.85
    note_h = 0.75 if s.note else 0
    avail = bottom - top - note_h - (0.15 if s.note else 0)
    n = max(1, len(points))
    gap = 0.25
    row_h = min(1.15, (avail - gap * (n - 1)) / n)
    y = top
    for i, p in enumerate(points):
        _add_rect(slide, 0.55, y, 12.25, row_h, LIGHT, line_color=LINE, rounded=True, radius=0.12)
        circ = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.85), Inches(y + row_h / 2 - 0.21), Inches(0.42), Inches(0.42))
        circ.fill.solid(); circ.fill.fore_color.rgb = GREEN_BG; circ.line.color.rgb = GREEN_BORDER; circ.line.width = Pt(1); circ.shadow.inherit = False
        _add_text(slide, 0.85, y + row_h / 2 - 0.21, 0.42, 0.42, "✓", 14, GREEN_TEXT, bold=True,
                  align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        size = _fit_font_size(p.text, 10.9, row_h - 0.2, 17, 12)
        _add_text(slide, 1.55, y + 0.1, 10.9, row_h - 0.2, p.text, size, BODY,
                  anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.25)
        y += row_h + gap
    _note_strip(slide, s, bottom, note_h or 0.75)


def _render_concept(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    top, bottom = 1.8, 6.85
    note_h = 0.75 if s.note else 0
    y = top
    if s.explanation:
        exp = _clip(s.explanation, 170)
        e_size = _fit_font_size(exp, 12.0, 1.25, 15, 11.5)
        e_h = min(1.3, max(0.55, math.ceil(_text_width_em(exp) / (12.0 * 72 / e_size)) * e_size * 1.35 / 72))
        _add_text(slide, 0.57, y, 12.2, e_h, exp, e_size, BODY, line_spacing=1.35)
        y += e_h + 0.28
    mid_bottom = bottom - note_h - (0.18 if s.note else 0)
    col_h = mid_bottom - y
    if s.example and col_h > 0.6:
        ex = _clip(s.example, 150)
        _add_rect(slide, 0.55, y, 6.0, col_h, BRAND_50, line_color=BRAND_100, rounded=True, radius=0.1)
        _label(slide, 0.85, y + 0.16, "具体例子")
        x_size = _fit_font_size(ex, 5.4, col_h - 0.6, 14, 10.5)
        _add_text(slide, 0.85, y + 0.5, 5.4, col_h - 0.65, ex, x_size, BODY, line_spacing=1.3)
    pts = s.points[:4]
    if pts and col_h > 0.6:
        px = 6.85 if s.example else 0.55
        pw = 5.95 if s.example else 12.25
        gap = 0.16
        row_h = min(1.05, (col_h - gap * (len(pts) - 1)) / len(pts))
        py = y
        for i, p in enumerate(pts):
            size = _fit_font_size(p.text, pw - 0.6, row_h, 14, 10.5)
            _add_rect(slide, px, py + 0.03, 0.36, 0.36, BRAND_100, rounded=True, radius=0.25)
            _add_text(slide, px, py + 0.03, 0.36, 0.36, str(i + 1), 12, BRAND_DARK, bold=True,
                      align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            _add_text(slide, px + 0.55, py, pw - 0.55, row_h, p.text, size,
                      BRAND_DARK if p.highlight else BODY, bold=p.highlight,
                      anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.25)
            py += row_h + gap
    _note_strip(slide, s, bottom, note_h or 0.75, bg=AMBER_BG, border=AMBER_BORDER, color=AMBER_TEXT)


def _code_box(slide, x, y, w, h, code, max_lines=14, max_chars=70):
    all_lines = code.content.split("\n")
    lines = [ln[:max_chars] for ln in all_lines[:max_lines]]
    if len(all_lines) > max_lines:
        lines.append("…")
    code_text = "\n".join(lines)
    _add_rect(slide, x, y, w, h, CODE_BG, rounded=True, radius=0.06)
    _add_rect(slide, x, y, w, 0.42, CODE_HEAD, rounded=True, radius=0.06)
    _add_rect(slide, x, y + 0.21, w, 0.21, CODE_HEAD)
    for i, c in enumerate([RGBColor(0xFB, 0x71, 0x85), RGBColor(0xFB, 0xBF, 0x24), RGBColor(0x34, 0xD3, 0x99)]):
        d = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.22 + i * 0.26), Inches(y + 0.14), Inches(0.14), Inches(0.14))
        d.fill.solid(); d.fill.fore_color.rgb = c; d.line.fill.background(); d.shadow.inherit = False
    _add_text(slide, x + 1.15, y + 0.06, w - 1.4, 0.3, code.language or "code", 10.5, MUTED, font=FONT_CODE)
    inner_w, inner_h = w - 0.6, h - 0.75
    max_line_em = max((_text_width_em(ln) for ln in lines), default=1)
    size_w = inner_w * 72 / max(0.1, max_line_em)
    size_h = inner_h * 72 / max(1, len(lines)) / 1.25
    c_size = max(8.5, min(13.5, size_w, size_h))
    _code_runs(slide, x + 0.3, y + 0.58, inner_w, inner_h, code_text, c_size)


def _out_h(output: str) -> float:
    total = len(output.split("\n"))
    n = min(6, total) + (1 if total > 6 else 0)
    return 0.55 + 0.24 * n


def _output_box(slide, x, y, w, h, output):
    _add_rect(slide, x, y, w, h, GREEN_BG, line_color=GREEN_BORDER, rounded=True, radius=0.1)
    _add_text(slide, x + 0.25, y + 0.1, w - 0.5, 0.28, "运行结果", 11, GREEN_TEXT, bold=True)
    all_out = output.split("\n")
    out_lines = [ln[:70] for ln in all_out[:6]]
    if len(all_out) > 6:
        out_lines.append("…")
    out_text = "\n".join(out_lines)
    o_em = max((_text_width_em(ln) for ln in out_lines), default=1)
    o_size = max(8.5, min(12.5, (w - 0.5) * 72 / o_em, (h - 0.5) * 72 / len(out_lines) / 1.25))
    _code_runs(slide, x + 0.25, y + 0.42, w - 0.5, h - 0.5, out_text, o_size, light=True)


def _render_code(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    top, bottom = 1.8, 6.9

    left_x, left_w = 0.55, 4.5
    y = top
    if s.explanation:
        exp = _clip(s.explanation, 160)
        e_size = _fit_font_size(exp, left_w, 1.1, 13.5, 10.5)
        e_h = min(1.1, max(0.45, math.ceil(_text_width_em(exp) / (left_w * 72 / e_size)) * e_size * 1.3 / 72))
        _add_text(slide, left_x, y, left_w, e_h, exp, e_size, MUTED, line_spacing=1.3)
        y += e_h + 0.2
    items = s.steps[:6] or s.points[:3]
    remain = bottom - y
    if items and remain > 0.4:
        gap = 0.12
        row_h = min(0.95, (remain - gap * (len(items) - 1)) / len(items))
        for i, p in enumerate(items):
            size = _fit_font_size(p.text, left_w - 0.45, row_h, 12.5, 9.5)
            _add_rect(slide, left_x, y + 0.02, 0.3, 0.3, BRAND_100, rounded=True, radius=0.25)
            _add_text(slide, left_x, y + 0.02, 0.3, 0.3, str(i + 1), 10.5, BRAND_DARK, bold=True,
                      align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            _add_text(slide, left_x + 0.45, y, left_w - 0.45, row_h, p.text, size,
                      BRAND_DARK if p.highlight else BODY, bold=p.highlight, line_spacing=1.22)
            y += row_h + gap

    code = s.code
    rx, rw = 5.45, 7.33
    if code is None:
        return
    has_output = bool(code.output)
    out_h = _out_h(code.output) if has_output else 0
    box_h = bottom - top - out_h - (0.2 if has_output else 0)
    _code_box(slide, rx, top, rw, box_h, code)
    if has_output:
        _output_box(slide, rx, top + box_h + 0.2, rw, out_h, code.output)


def _render_result(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    top, bottom = 1.8, 6.85
    code = s.code
    code_h = 2.2 if code else 0
    if code:
        _code_box(slide, 0.55, top, 12.25, code_h, code, max_lines=8)
    y = top + code_h + (0.25 if code else 0)
    remain = bottom - y
    if code and code.output:
        _output_box(slide, 0.55, y, 5.6, remain, code.output)
    px = 6.45 if code and code.output else 0.55
    pw = 6.35 if code and code.output else 12.25
    yy = y
    if s.explanation:
        e_size = _fit_font_size(_clip(s.explanation, 100), pw, 0.6, 13, 10.5)
        _add_text(slide, px, yy, pw, 0.6, _clip(s.explanation, 100), e_size, MUTED, line_spacing=1.25)
        yy += 0.65
    pts = s.points[:4]
    rem2 = bottom - yy
    if pts and rem2 > 0.3:
        gap = 0.12
        row_h = min(0.9, (rem2 - gap * (len(pts) - 1)) / len(pts))
        for i, p in enumerate(pts):
            size = _fit_font_size(p.text, pw - 0.45, row_h, 13, 10)
            _add_rect(slide, px, yy + 0.02, 0.3, 0.3, BRAND_100, rounded=True, radius=0.25)
            _add_text(slide, px, yy + 0.02, 0.3, 0.3, str(i + 1), 10.5, BRAND_DARK, bold=True,
                      align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            _add_text(slide, px + 0.45, yy, pw - 0.45, row_h, p.text, size, BODY, line_spacing=1.22)
            yy += row_h + gap


def _render_case(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    top, bottom = 1.8, 6.85
    y = top
    if s.scenario:
        sc = _clip(s.scenario, 120)
        _add_rect(slide, 0.55, y, 12.25, 0.85, BRAND_50, line_color=BRAND_100, rounded=True, radius=0.12)
        _label(slide, 0.85, y + 0.1, "案例背景")
        size = _fit_font_size(sc, 10.6, 0.5, 13, 10)
        _add_text(slide, 2.3, y + 0.08, 10.2, 0.7, sc, size, BODY, anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.2)
        y += 1.05
    elif s.example and not s.code:
        ex = _clip(s.example, 160)
        ex_h = 1.3
        _add_rect(slide, 0.55, y, 12.25, ex_h, LIGHT, line_color=LINE, rounded=True, radius=0.1)
        _label(slide, 0.85, y + 0.12, "案例材料")
        size = _fit_font_size(ex, 11.3, ex_h - 0.5, 13.5, 10.5)
        _add_text(slide, 0.85, y + 0.45, 11.3, ex_h - 0.55, ex, size, BODY, line_spacing=1.3)
        y += ex_h + 0.25
    code = s.code
    if code:
        has_output = bool(code.output)
        out_h = _out_h(code.output) if has_output else 0
        box_h = bottom - y - out_h - (0.18 if has_output else 0)
        _code_box(slide, 0.55, y, 7.0, box_h, code, max_lines=10)
        if has_output:
            _output_box(slide, 0.55, y + box_h + 0.18, 7.0, out_h, code.output)
        rx, rw = 7.85, 4.95
    else:
        rx, rw = 0.55, 12.25
    pts = s.points[:4]
    note_h = 0.8 if s.note else 0
    avail = bottom - y - note_h - (0.15 if s.note else 0)
    if pts and avail > 0.3:
        gap = 0.14
        row_h = min(1.0, (avail - gap * (len(pts) - 1)) / len(pts))
        yy = y
        for i, p in enumerate(pts):
            size = _fit_font_size(p.text, rw - 0.45, row_h, 13, 10)
            d = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(rx + 0.03), Inches(yy + 0.1), Inches(0.12), Inches(0.12))
            d.fill.solid(); d.fill.fore_color.rgb = BRAND; d.line.fill.background(); d.shadow.inherit = False
            _add_text(slide, rx + 0.32, yy, rw - 0.32, row_h, p.text, size,
                      BRAND_DARK if p.highlight else BODY, bold=p.highlight, line_spacing=1.25)
            yy += row_h + gap
    if s.note:
        note = _clip("知识小结：" + s.note, 110)
        _add_rect(slide, rx, bottom - note_h, rw, note_h, AMBER_BG, line_color=AMBER_BORDER, rounded=True, radius=0.12)
        n_size = _fit_font_size(note, rw - 0.5, note_h - 0.2, 12, 9.5)
        _add_text(slide, rx + 0.25, bottom - note_h + 0.1, rw - 0.5, note_h - 0.2, note, n_size, AMBER_TEXT,
                  anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.2)


def _render_compare(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    cmp = s.compare
    if not cmp or not cmp.rows:
        _render_bullets(slide, s, page, total, deck_title)
        return
    top, bottom = 1.9, 6.85
    note_h = 0.75 if s.note else 0
    rows = cmp.rows[:5]
    head_h = 0.6
    avail = bottom - top - note_h - (0.15 if s.note else 0) - head_h
    row_h = min(0.95, avail / len(rows))
    ax, aw = 0.55, 2.5
    bw = (12.25 - aw - 0.2) / 2
    bx = ax + aw + 0.1
    cx = bx + bw + 0.1
    _add_rect(slide, ax, top, aw, head_h, LIGHT, rounded=True, radius=0.1)
    _add_text(slide, ax, top, aw, head_h, "对比维度", 13, MUTED, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    _add_rect(slide, bx, top, bw, head_h, BRAND, rounded=True, radius=0.1)
    _add_text(slide, bx, top, bw, head_h, _clip(cmp.a_name, 20), 14, WHITE, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    _add_rect(slide, cx, top, bw, head_h, VIOLET, rounded=True, radius=0.1)
    _add_text(slide, cx, top, bw, head_h, _clip(cmp.b_name, 20), 14, WHITE, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    y = top + head_h + 0.12
    for r in rows:
        _add_rect(slide, ax, y, aw, row_h - 0.1, LIGHT, line_color=LINE, rounded=True, radius=0.1)
        a_size = _fit_font_size(r.aspect, aw - 0.3, row_h - 0.25, 12.5, 9.5)
        _add_text(slide, ax + 0.15, y, aw - 0.3, row_h - 0.1, r.aspect, a_size, INK, bold=True,
                  align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.15)
        for x, w, txt in ((bx, bw, r.a), (cx, bw, r.b)):
            _add_rect(slide, x, y, w, row_h - 0.1, WHITE, line_color=LINE, rounded=True, radius=0.1)
            t_size = _fit_font_size(txt, w - 0.4, row_h - 0.25, 12.5, 9.5)
            _add_text(slide, x + 0.2, y, w - 0.4, row_h - 0.1, txt, t_size, BODY,
                      anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.2)
        y += row_h
    _note_strip(slide, s, bottom, note_h or 0.75)


def _render_flow(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    steps = s.flow[:5]
    if not steps:
        _render_bullets(slide, s, page, total, deck_title)
        return
    top, bottom = 1.8, 6.85
    y = top
    if s.explanation:
        e_size = _fit_font_size(_clip(s.explanation, 100), 12.2, 0.6, 14, 11)
        _add_text(slide, 0.57, y, 12.2, 0.6, _clip(s.explanation, 100), e_size, MUTED, line_spacing=1.25)
        y += 0.75
    note_h = 0.75 if s.note else 0
    card_top = y + 0.3
    card_h = min(3.0, bottom - note_h - (0.2 if s.note else 0) - card_top)
    n = len(steps)
    gap = 0.45
    card_w = (12.25 - gap * (n - 1)) / n
    for i, st in enumerate(steps):
        x = 0.55 + i * (card_w + gap)
        _add_rect(slide, x, card_top, card_w, card_h, LIGHT, line_color=LINE, rounded=True, radius=0.1)
        _add_rect(slide, x, card_top, card_w, 0.07, BRAND, rounded=True, radius=0.5)
        circ = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + card_w / 2 - 0.26), Inches(card_top + 0.3), Inches(0.52), Inches(0.52))
        circ.fill.solid(); circ.fill.fore_color.rgb = BRAND; circ.line.fill.background(); circ.shadow.inherit = False
        _add_text(slide, x + card_w / 2 - 0.26, card_top + 0.3, 0.52, 0.52, str(i + 1), 16, WHITE, bold=True,
                  align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        l_size = _fit_font_size(st.label, card_w - 0.4, 0.6, 15, 11)
        _add_text(slide, x + 0.2, card_top + 1.0, card_w - 0.4, 0.6, st.label, l_size, INK, bold=True,
                  align=PP_ALIGN.CENTER, line_spacing=1.15)
        if st.desc:
            d_size = _fit_font_size(st.desc, card_w - 0.4, card_h - 1.8, 12, 9.5)
            _add_text(slide, x + 0.2, card_top + 1.65, card_w - 0.4, card_h - 1.8, st.desc, d_size, MUTED,
                      align=PP_ALIGN.CENTER, line_spacing=1.25)
        if i < n - 1:
            _add_text(slide, x + card_w + 0.02, card_top + card_h / 2 - 0.25, gap - 0.04, 0.5, "→", 18, BRAND,
                      bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    _note_strip(slide, s, bottom, note_h or 0.75)


def _render_mistakes(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    ms = s.mistakes[:4]
    if not ms:
        _render_bullets(slide, s, page, total, deck_title)
        return
    top, bottom = 1.9, 6.85
    note_h = 0.75 if s.note else 0
    avail = bottom - top - note_h - (0.15 if s.note else 0)
    gap = 0.25
    row_h = min(1.6, (avail - gap * (len(ms) - 1)) / len(ms))
    y = top
    for m in ms:
        ww, fw = 4.2, 4.2
        wx, fx, wx2 = 0.55, 5.05, 9.45
        _add_rect(slide, wx, y, ww, row_h, RED_BG, line_color=RED_BORDER, rounded=True, radius=0.1)
        _add_text(slide, wx + 0.2, y + 0.1, ww - 0.4, 0.26, "✕ 错误写法", 10.5, RED_TEXT, bold=True)
        w_size = _fit_font_size(m.wrong, ww - 0.4, row_h - 0.5, 12, 9, line_spacing=1.2)
        _add_text(slide, wx + 0.2, y + 0.42, ww - 0.4, row_h - 0.5, m.wrong, w_size, RED_TEXT, font=FONT_CODE, line_spacing=1.2)
        _add_text(slide, wx + ww, y + row_h / 2 - 0.25, fx - wx - ww, 0.5, "→", 14, MUTED, bold=True,
                  align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        _add_rect(slide, fx, y, fw, row_h, GREEN_BG, line_color=GREEN_BORDER, rounded=True, radius=0.1)
        _add_text(slide, fx + 0.2, y + 0.1, fw - 0.4, 0.26, "✓ 正确写法", 10.5, GREEN_TEXT, bold=True)
        f_size = _fit_font_size(m.fix, fw - 0.4, row_h - 0.5, 12, 9, line_spacing=1.2)
        _add_text(slide, fx + 0.2, y + 0.42, fw - 0.4, row_h - 0.5, m.fix, f_size, GREEN_TEXT, font=FONT_CODE, line_spacing=1.2)
        why_w = 12.8 - wx2
        _add_text(slide, wx2, y + 0.05, why_w, 0.26, "原因", 10.5, MUTED, bold=True)
        y_size = _fit_font_size(m.why, why_w, row_h - 0.4, 11, 8.5)
        _add_text(slide, wx2, y + 0.35, why_w, row_h - 0.4, m.why, y_size, BODY, line_spacing=1.25)
        y += row_h + gap
    _note_strip(slide, s, bottom, note_h or 0.75, bg=AMBER_BG, border=AMBER_BORDER, color=AMBER_TEXT)


def _render_exercise(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    points = s.points[:4]
    top, bottom = 1.85, 6.85
    note_h = 0.85 if s.note else 0
    avail = bottom - top - note_h - (0.2 if s.note else 0)
    n = max(1, len(points))
    gap = 0.22
    row_h = min(1.15, (avail - gap * (n - 1)) / n)
    y = top
    for i, p in enumerate(points):
        _add_rect(slide, 0.55, y, 12.25, row_h, BRAND_50, line_color=BRAND_100, rounded=True, radius=0.12)
        _add_text(slide, 0.85, y, 1.3, row_h, f"任务 {i + 1}", 15, BRAND, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        size = _fit_font_size(p.text, 10.3, row_h - 0.2, 15.5, 11)
        _add_text(slide, 2.25, y + 0.1, 10.3, row_h - 0.2, p.text, size, BODY,
                  anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.25)
        y += row_h + gap
    if s.note:
        note = _clip("提示：" + s.note, 110)
        _add_rect(slide, 0.55, bottom - note_h, 12.25, note_h, AMBER_BG, line_color=AMBER_BORDER, rounded=True, radius=0.12)
        n_size = _fit_font_size(note, 11.6, note_h - 0.2, 13.5, 10)
        _add_text(slide, 0.85, bottom - note_h + 0.1, 11.6, note_h - 0.2, note, n_size, AMBER_TEXT,
                  anchor=MSO_ANCHOR.MIDDLE)


def _render_answer(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    sols = s.solutions[:4]
    if not sols:
        _render_bullets(slide, s, page, total, deck_title)
        return
    top, bottom = 1.85, 6.85
    note_h = 0.7 if s.note else 0
    avail = bottom - top - note_h - (0.15 if s.note else 0)
    n = len(sols)
    cols = 2 if n > 2 else 1
    rows = math.ceil(n / cols)
    gap = 0.22
    row_h = (avail - gap * (rows - 1)) / rows
    card_w = (12.25 - (gap if cols == 2 else 0)) / cols
    for i, sol in enumerate(sols):
        r, c = divmod(i, cols)
        x = 0.55 + c * (card_w + gap)
        y = top + r * (row_h + gap)
        _add_rect(slide, x, y, card_w, row_h, LIGHT, line_color=LINE, rounded=True, radius=0.1)
        _add_rect(slide, x + 0.25, y + 0.16, 0.62, 0.36, BRAND, rounded=True, radius=0.3)
        _add_text(slide, x + 0.25, y + 0.16, 0.62, 0.36, f"Q{i + 1}", 11, WHITE, bold=True,
                  align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        q_size = _fit_font_size(sol.q, card_w - 1.3, 0.45, 13, 10)
        _add_text(slide, x + 1.05, y + 0.14, card_w - 1.3, 0.45, sol.q, q_size, INK, bold=True, line_spacing=1.15)
        a_size = _fit_font_size(sol.a, card_w - 0.6, 0.6, 12.5, 9.5)
        _add_text(slide, x + 0.3, y + 0.62, card_w - 0.6, 0.6, "答案：" + sol.a, a_size, GREEN_TEXT, bold=True, line_spacing=1.2)
        why_h = row_h - 1.3
        if why_h > 0.25 and sol.why:
            w_size = _fit_font_size(sol.why, card_w - 0.6, why_h, 11, 8.5)
            _add_text(slide, x + 0.3, y + 1.28, card_w - 0.6, why_h, "解析：" + sol.why, w_size, MUTED, line_spacing=1.25)
    _note_strip(slide, s, bottom, note_h or 0.7)


def _render_summary(slide, s: Slide, page, total, deck_title):
    _header(slide, s.title, page, total, deck_title)
    points = s.points[:6]
    if not points:
        return
    top, bottom = 1.85, 6.85
    cols = 2
    rows = math.ceil(len(points) / cols)
    gap = 0.3
    card_w = (12.25 - gap) / cols
    card_h = min(1.5, (bottom - top - gap * (rows - 1)) / rows)
    for i, p in enumerate(points):
        r, c = divmod(i, cols)
        x = 0.55 + c * (card_w + gap)
        y = top + r * (card_h + gap)
        _add_rect(slide, x, y, card_w, card_h, LIGHT, line_color=LINE, rounded=True, radius=0.12)
        circ = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.25), Inches(y + card_h / 2 - 0.21), Inches(0.42), Inches(0.42))
        circ.fill.solid(); circ.fill.fore_color.rgb = BRAND; circ.line.fill.background(); circ.shadow.inherit = False
        _add_text(slide, x + 0.25, y + card_h / 2 - 0.21, 0.42, 0.42, str(i + 1), 13, WHITE, bold=True,
                  align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        size = _fit_font_size(p.text, card_w - 1.0, card_h - 0.3, 15, 11)
        _add_text(slide, x + 0.85, y + 0.15, card_w - 1.05, card_h - 0.3, p.text, size,
                  BRAND_DARK if p.highlight else BODY, bold=p.highlight,
                  anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.25)


def build_deck(deck: DeckContent, out_path: Path) -> Path:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]
    total = len(deck.slides)

    renderers = {
        "intro": _render_intro,
        "objectives": _render_objectives,
        "concept": _render_concept,
        "result": _render_result,
        "case": _render_case,
        "compare": _render_compare,
        "flow": _render_flow,
        "mistakes": _render_mistakes,
        "answer": _render_answer,
        "summary": _render_summary,
        "exercise": _render_exercise,
    }

    for i, s in enumerate(deck.slides):
        slide = prs.slides.add_slide(blank)
        layout = s.layout
        if i == 0:
            layout = "cover"
        if layout == "cover":
            _render_cover(slide, s, deck)
        elif layout == "code" and s.code:
            _render_code(slide, s, i + 1, total, deck.title)
        elif layout in renderers:
            renderers[layout](slide, s, i + 1, total, deck.title)
        else:
            _render_bullets(slide, s, i + 1, total, deck.title)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return out_path