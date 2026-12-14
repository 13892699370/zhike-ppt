import type { DeckContent, Slide, SlidePoint } from "./types.ts";

const SLIDE_W = Math.trunc(13.333 * 914400);
const SLIDE_H = Math.trunc(7.5 * 914400);
const emu = (inch: number) => Math.trunc(inch * 914400);
const pt = (v: number) => Math.trunc(v * 12700);
const sz = (v: number) => Math.round(v * 100);

const BRAND = "4F46E5", BRAND_DARK = "3730A3", VIOLET = "7C3AED";
const INK = "1E293B", BODY = "334155", MUTED = "64748B";
const LIGHT = "F8FAFC", LINE = "E2E8F0", WHITE = "FFFFFF";
const BRAND_50 = "EEF2FF", BRAND_100 = "E0E7FF";
const CODE_BG = "0F172A", CODE_HEAD = "1E293B", CODE_TEXT = "E2E8F0";
const CODE_COMMENT = "64748B", CODE_STRING = "FBBF24", CODE_KEYWORD = "C084FC", CODE_NUMBER = "34D399";
const GREEN_BG = "ECFDF5", GREEN_BORDER = "A7F3D0", GREEN_TEXT = "065F46";
const AMBER_BG = "FFFBEB", AMBER_BORDER = "FDE68A", AMBER_TEXT = "92400E";
const RED_BG = "FEF2F2", RED_BORDER = "FECACA", RED_TEXT = "B91C1C";
const FONT_CN = "Microsoft YaHei", FONT_CODE = "Consolas";

const KEYWORDS = new Set([
  "def", "return", "if", "else", "elif", "for", "while", "import", "from",
  "class", "True", "False", "None", "in", "not", "and", "or", "with", "as",
  "try", "except", "finally", "lambda", "pass", "break", "continue", "print",
  "input", "range", "len", "int", "str", "float", "list", "dict", "set"
]);
const TOKEN_RE = /(#[^\n]*|"[^"]*"|'[^']*'|\b[A-Za-z_][A-Za-z_0-9]*\b|\b\d+(?:\.\d+)?\b)/g;

interface Pal { bg: string; accent: string; soft: string; text: string }
const COVER_THEMES: Record<string, Pal> = {
  code: { bg: "0B1220", accent: "22D3EE", soft: "16233A", text: "9FB3C8" },
  math: { bg: "0C1A24", accent: "38BDF8", soft: "122836", text: "9FB8C8" },
  physics: { bg: "12102A", accent: "FBBF24", soft: "1D1A3A", text: "B0ACC8" },
  history: { bg: "1C1917", accent: "D6B98C", soft: "2A2522", text: "B8AEA2" },
  general: { bg: "0F172A", accent: "818CF8", soft: "1A243C", text: "A5B0C8" }
};

function inferTheme(deckTitle: string, slide: Slide): string {
  if (slide.theme) return slide.theme;
  const t = (deckTitle + " " + (slide.category ?? "")).toLowerCase();
  if (["python", "code", "编程", "代码", "程序", "java", "c++", "函数调用"].some((k) => t.includes(k))) return "code";
  if (["数学", "函数", "方程", "几何", "代数", "概率"].some((k) => t.includes(k))) return "math";
  if (["物理", "化学", "力学", "电路", "科学", "能量"].some((k) => t.includes(k))) return "physics";
  if (["历史", "朝代", "文明", "战争", "古代"].some((k) => t.includes(k))) return "history";
  return "general";
}

function textWidthEm(text: string): number {
  let w = 0;
  for (const ch of text) w += (ch.codePointAt(0) ?? 0) > 0x2e7f ? 1 : 0.55;
  return w;
}

function fitFontSize(text: string, boxW: number, boxH: number, base: number, minimum: number, lineSpacing = 1.3): number {
  let size = base;
  while (size > minimum) {
    const charsPerLine = Math.max(1, (boxW * 72) / size);
    let lines = 0;
    for (const seg of text.split("\n")) lines += Math.max(1, Math.ceil(textWidthEm(seg) / charsPerLine));
    if ((lines * size * lineSpacing) / 72 <= boxH) return size;
    size -= 0.5;
  }
  return minimum;
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

interface Run { text: string; size: number; color: string; bold?: boolean; font?: string; ea?: boolean; lang?: boolean }
interface Para { runs: Run[]; align?: "l" | "ctr" | "r"; lineSpacing?: number }

class SlideShapes {
  parts: string[] = [];
  private id = 2;

  private spPr(x: number, y: number, w: number, h: number, prst: string, adj: number | null, fill: string | null, line: string | null, lineWidth: number, rotation: number): string {
    const rot = rotation ? ` rot="${Math.trunc(rotation * 60000)}"` : "";
    const av = adj == null ? "<a:avLst/>" : `<a:avLst><a:gd name="adj" fmla="val ${Math.trunc(adj * 100000)}"/></a:avLst>`;
    const fillXml = fill == null ? "<a:noFill/>" : `<a:solidFill><a:srgbClr val="${fill}"/></a:solidFill>`;
    const lnXml = line == null ? "<a:ln><a:noFill/></a:ln>" : `<a:ln w="${pt(lineWidth)}"><a:solidFill><a:srgbClr val="${line}"/></a:solidFill></a:ln>`;
    return `<p:spPr><a:xfrm${rot}><a:off x="${emu(x)}" y="${emu(y)}"/><a:ext cx="${emu(w)}" cy="${emu(h)}"/></a:xfrm><a:prstGeom prst="${prst}">${av}</a:prstGeom>${fillXml}${lnXml}<a:effectLst/></p:spPr>`;
  }

  private nv(name: string, txBox: boolean): string {
    return `<p:nvSpPr><p:cNvPr id="${this.id++}" name="${esc(name)}"/><p:cNvSpPr${txBox ? ' txBox="1"' : ""}/><p:nvPr/></p:nvSpPr>`;
  }

  rect(x: number, y: number, w: number, h: number, fill: string | null, line: string | null = null, rounded = false, radius = 0.08): void {
    const prst = rounded ? "roundRect" : "rect";
    this.parts.push(`<p:sp>${this.nv("Rectangle", false)}${this.spPr(x, y, w, h, prst, rounded ? radius : null, fill, line, 1, 0)}</p:sp>`);
  }

  oval(x: number, y: number, w: number, h: number, fill: string | null, line: string | null = null, lineWidth = 1, rotation = 0): void {
    this.parts.push(`<p:sp>${this.nv("Oval", false)}${this.spPr(x, y, w, h, "ellipse", null, fill, line, lineWidth, rotation)}</p:sp>`);
  }

  triangle(x: number, y: number, w: number, h: number, line: string, lineWidth = 1.5): void {
    this.parts.push(`<p:sp>${this.nv("Triangle", false)}${this.spPr(x, y, w, h, "triangle", null, null, line, lineWidth, 0)}</p:sp>`);
  }

  text(x: number, y: number, w: number, h: number, text: string, size: number, color: string, bold = false, font = FONT_CN, align: "l" | "ctr" | "r" = "l", anchor: "t" | "ctr" = "t", lineSpacing = 1.25): void {
    const paras: Para[] = text.split("\n").map((ln) => ({
      align, lineSpacing,
      runs: [{ text: ln, size, color, bold, font, ea: true, lang: true }]
    }));
    this.txBody(x, y, w, h, paras, true, anchor);
  }

  code(x: number, y: number, w: number, h: number, code: string, size: number, light = false): void {
    const [cDefault, cComment, cString, cKeyword, cNumber] = light
      ? [GREEN_TEXT, MUTED, "B45309", "6D28D9", "047857"]
      : [CODE_TEXT, CODE_COMMENT, CODE_STRING, CODE_KEYWORD, CODE_NUMBER];
    const paras: Para[] = code.split("\n").map((ln) => {
      const runs: Run[] = [];
      const push = (t: string, c: string) => runs.push({ text: t, size, color: c, font: FONT_CODE });
      let pos = 0;
      for (const m of ln.matchAll(TOKEN_RE)) {
        const start = m.index ?? 0;
        if (start > pos) push(ln.slice(pos, start), cDefault);
        const tok = m[0];
        const color = tok.startsWith("#") ? cComment
          : tok[0] === '"' || tok[0] === "'" ? cString
          : KEYWORDS.has(tok) ? cKeyword
          : tok[0] >= "0" && tok[0] <= "9" ? cNumber
          : cDefault;
        push(tok, color);
        pos = start + tok.length;
      }
      if (pos < ln.length) push(ln.slice(pos), cDefault);
      if (!ln) push(" ", cDefault);
      return { lineSpacing: 1.25, runs };
    });
    this.txBody(x, y, w, h, paras, false, "t");
  }

  private txBody(x: number, y: number, w: number, h: number, paras: Para[], wrap: boolean, anchor: "t" | "ctr"): void {
    const body = paras.map((p) => {
      const algn = p.align && p.align !== "l" ? ` algn="${p.align}"` : "";
      const lnSpc = p.lineSpacing ? `<a:lnSpc><a:spcPct val="${Math.trunc(p.lineSpacing * 100000)}"/></a:lnSpc>` : "";
      const runs = p.runs.map((r) => {
        const b = r.bold ? ' b="1"' : "";
        const lang = r.lang ? ' lang="zh-CN"' : "";
        const ea = r.ea ? `<a:ea typeface="${esc(r.font ?? FONT_CN)}"/>` : "";
        return `<a:r><a:rPr${lang} sz="${sz(r.size)}"${b} dirty="0"><a:solidFill><a:srgbClr val="${r.color}"/></a:solidFill><a:latin typeface="${esc(r.font ?? FONT_CN)}"/>${ea}</a:rPr><a:t>${esc(r.text)}</a:t></a:r>`;
      }).join("");
      return `<a:p><a:pPr${algn}>${lnSpc}</a:pPr>${runs}</a:p>`;
    }).join("");
    const spPr = `<p:spPr><a:xfrm><a:off x="${emu(x)}" y="${emu(y)}"/><a:ext cx="${emu(w)}" cy="${emu(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln></p:spPr>`;
    this.parts.push(`<p:sp>${this.nv("TextBox", true)}${spPr}<p:txBody><a:bodyPr wrap="${wrap ? "square" : "none"}" lIns="0" rIns="0" tIns="0" bIns="0" anchor="${anchor}"><a:noAutofit/></a:bodyPr><a:lstStyle/>${body}</p:txBody></p:sp>`);
  }
}

type S = SlideShapes;

function header(s: S, title: string, page: number, total: number, deckTitle: string): void {
  s.text(0.55, 0.32, 6, 0.3, "智课 PPT", 10.5, BRAND, true);
  const tSize = fitFontSize(title, 12.2, 0.75, 28, 20, 1.15);
  s.text(0.55, 0.62, 12.2, 0.8, title, tSize, INK, true, FONT_CN, "l", "t", 1.15);
  s.rect(0.57, 1.42, 1.0, 0.055, BRAND, null, true, 0.5);
  s.text(0.55, 7.08, 8, 0.3, deckTitle.slice(0, 40), 9, MUTED);
  s.text(11.8, 7.08, 1.0, 0.3, `${page} / ${total}`, 9, MUTED, false, FONT_CN, "r");
}

function label(s: S, x: number, y: number, text: string, color = BRAND): void {
  s.text(x, y, 4, 0.28, text, 11, color, true);
}

function coverMotif(s: S, theme: string, pal: Pal): void {
  const { accent, soft } = pal;
  if (theme === "code") {
    s.rect(8.55, 1.35, 4.2, 3.5, soft, null, true, 0.05);
    s.rect(8.55, 1.35, 4.2, 0.4, CODE_HEAD, null, true, 0.05);
    s.rect(8.55, 1.55, 4.2, 0.2, CODE_HEAD);
    ["FB7185", "FBBF24", "34D399"].forEach((c, i) => s.oval(8.78 + i * 0.24, 1.48, 0.13, 0.13, c));
    const wm = 'print("Hello, class!")\n\nname = "同学"\nprint("你好,", name)\n\n# 输出：\n# Hello, class!\n# 你好, 同学';
    s.code(8.85, 1.95, 3.7, 2.7, wm, 12);
    s.text(8.7, 5.2, 4.0, 1.2, "{ }", 60, "1E3A52", true, FONT_CODE);
    s.rect(8.55, 5.15, 2.6, 0.06, accent, null, true, 0.5);
  } else if (theme === "math") {
    s.oval(9.0, 1.5, 3.4, 3.4, null, accent, 1.5);
    s.triangle(9.5, 2.2, 2.6, 2.4, "34D399", 1.5);
    for (let gx = 0; gx < 4; gx++) s.rect(8.7 + gx * 1.1, 5.3, 0.02, 1.3, "1B3342");
    for (let gy = 0; gy < 3; gy++) s.rect(8.7, 5.3 + gy * 0.65, 3.32, 0.02, "1B3342");
    s.text(8.75, 5.5, 3.4, 1.0, "∑  π  √  ∞", 24, accent, false, FONT_CODE);
  } else if (theme === "physics") {
    const cx = 10.6, cy = 3.3;
    for (const rot of [0, 60, 120]) s.oval(cx - 1.9, cy - 0.75, 3.8, 1.5, null, accent, 1.2, rot);
    s.oval(cx - 0.16, cy - 0.16, 0.32, 0.32, accent);
    ([[1.6, -0.5], [-1.7, 0.4], [0.4, 1.1]] as const).forEach(([dx, dy]) => s.oval(cx + dx, cy + dy, 0.14, 0.14, "E2E8F0"));
    s.text(8.8, 5.4, 3.6, 0.9, "E = mc²", 26, "6B6494", false, FONT_CODE);
  } else if (theme === "history") {
    s.rect(10.55, 1.3, 0.035, 4.9, accent);
    for (let i = 0; i < 4; i++) {
      const y = 1.55 + i * 1.25;
      s.oval(10.44, y, 0.26, 0.26, accent);
      s.rect(10.95, y - 0.12, 1.75, 0.62, soft, null, true, 0.12);
      s.rect(8.6, y + 0.02, 1.5, 0.02, "3A332E");
    }
    s.text(8.6, 5.6, 3.9, 0.8, "以史为鉴", 22, "6B6055", true);
  } else {
    [3.6, 2.7, 1.8].forEach((r, i) => s.oval(10.6 - r / 2, 3.3 - r / 2, r, r, null, i === 2 ? accent : "2A3654", 1.2));
    s.oval(10.45, 3.15, 0.3, 0.3, accent);
    s.rect(8.7, 5.5, 3.8, 0.06, "2A3654", null, true, 0.5);
  }
}

function renderCover(s: S, slide: Slide, deck: DeckContent): void {
  const theme = inferTheme(deck.title, slide);
  const pal = COVER_THEMES[theme];
  s.rect(0, 0, 13.333, 7.5, pal.bg);
  s.rect(0, 7.34, 13.333, 0.16, pal.accent);
  coverMotif(s, theme, pal);
  s.text(0.85, 0.62, 7, 0.32, "智课 PPT · AI 教学课件", 12, pal.text, true);
  const chips = [slide.category, slide.level].filter((c): c is string => Boolean(c));
  let x = 0.85;
  for (const c of chips) {
    const w = Math.max(1.2, textWidthEm(c) * 0.185 + 0.5);
    s.rect(x, 1.42, w, 0.46, pal.soft, pal.accent, true, 0.5);
    s.text(x, 1.42, w, 0.46, c, 12, pal.accent, false, FONT_CN, "ctr", "ctr");
    x += w + 0.22;
  }
  if (slide.en_title) s.text(0.87, 2.16, 7.3, 0.34, slide.en_title.toUpperCase(), 12, pal.accent, true, FONT_CODE);
  const title = slide.title || deck.title;
  const tSize = fitFontSize(title, 7.4, 2.0, 42, 26, 1.18);
  s.text(0.85, 2.62, 7.4, 2.0, title, tSize, WHITE, true, FONT_CN, "l", "t", 1.18);
  const tagline = slide.tagline || slide.subtitle || deck.subtitle || "";
  if (tagline) {
    const gSize = fitFontSize(tagline, 7.2, 1.0, 16, 12);
    s.text(0.85, 4.85, 7.2, 1.0, tagline, gSize, pal.text, false, FONT_CN, "l", "t", 1.35);
  }
  s.rect(0.87, 6.35, 0.5, 0.045, pal.accent, null, true, 0.5);
  s.text(0.85, 6.6, 7.2, 0.35, `教学对象 · ${deck.audience}`, 12, pal.text);
}

function renderBullets(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const points = (slide.points ?? []).slice(0, 5);
  if (!points.length) return;
  const top = 1.85, bottom = 6.85;
  const noteH = slide.note ? 0.75 : 0;
  const avail = bottom - top - noteH - (slide.note ? 0.15 : 0);
  const rowGap = 0.22;
  const n = points.length;
  const rowH = (avail - rowGap * (n - 1)) / n;
  let y = top;
  points.forEach((p, i) => {
    const size = fitFontSize(p.text, 11.2, rowH, 19, 13);
    s.rect(0.57, y + 0.04, 0.42, 0.42, BRAND_100, null, true, 0.25);
    s.text(0.57, y + 0.04, 0.42, 0.42, String(i + 1), 14, BRAND_DARK, true, FONT_CN, "ctr", "ctr");
    s.text(1.25, y, 11.4, rowH, p.text, size, p.highlight ? BRAND_DARK : BODY, Boolean(p.highlight), FONT_CN, "l", "ctr", 1.25);
    y += rowH + rowGap;
  });
  if (slide.note) {
    const note = slide.note.slice(0, 100);
    s.rect(0.55, bottom - noteH, 12.25, noteH, LIGHT, null, true, 0.15);
    const nSize = fitFontSize(note, 11.7, noteH - 0.2, 13, 10);
    s.text(0.85, bottom - noteH + 0.1, 11.7, noteH - 0.2, note, nSize, MUTED, false, FONT_CN, "l", "ctr");
  }
}

function noteStrip(s: S, slide: Slide, bottom = 6.85, h = 0.75, bg = LIGHT, border: string | null = null, color = MUTED): number {
  if (!slide.note) return 0;
  const note = slide.note.slice(0, 110);
  s.rect(0.55, bottom - h, 12.25, h, bg, border, true, 0.15);
  const nSize = fitFontSize(note, 11.7, h - 0.2, 13, 10);
  s.text(0.85, bottom - h + 0.1, 11.7, h - 0.2, note, nSize, color, false, FONT_CN, "l", "ctr");
  return h;
}

function renderIntro(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const top = 1.85, bottom = 6.85;
  const noteH = slide.note ? 0.75 : 0;
  let y = top;
  if (slide.scenario) {
    const sc = slide.scenario.slice(0, 160);
    const scH = 1.7;
    s.rect(0.55, y, 12.25, scH, BRAND_50, BRAND_100, true, 0.1);
    s.rect(0.55, y, 0.09, scH, BRAND);
    label(s, 0.95, y + 0.16, "情境导入");
    const size = fitFontSize(sc, 11.3, scH - 0.6, 16, 12);
    s.text(0.95, y + 0.5, 11.3, scH - 0.62, sc, size, BODY, false, FONT_CN, "l", "t", 1.35);
    y += scH + 0.3;
  }
  const pts = (slide.points ?? []).slice(0, 3);
  const remain = bottom - noteH - (slide.note ? 0.15 : 0) - y;
  if (pts.length && remain > 0.4) {
    const rowH = Math.min(1.0, (remain - 0.18 * (pts.length - 1)) / pts.length);
    for (const p of pts) {
      const size = fitFontSize(p.text, 11.3, rowH, 16, 12);
      s.oval(0.62, y + rowH / 2 - 0.07, 0.14, 0.14, BRAND);
      s.text(1.0, y, 11.5, rowH, p.text, size, BODY, false, FONT_CN, "l", "ctr", 1.3);
      y += rowH + 0.18;
    }
  }
  noteStrip(s, slide, bottom, noteH || 0.75);
}

function renderObjectives(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const points = (slide.points ?? []).slice(0, 4);
  const top = 1.95, bottom = 6.85;
  const noteH = slide.note ? 0.75 : 0;
  const avail = bottom - top - noteH - (slide.note ? 0.15 : 0);
  const n = Math.max(1, points.length);
  const gap = 0.25;
  const rowH = Math.min(1.15, (avail - gap * (n - 1)) / n);
  let y = top;
  for (const p of points) {
    s.rect(0.55, y, 12.25, rowH, LIGHT, LINE, true, 0.12);
    s.oval(0.85, y + rowH / 2 - 0.21, 0.42, 0.42, GREEN_BG, GREEN_BORDER, 1);
    s.text(0.85, y + rowH / 2 - 0.21, 0.42, 0.42, "✓", 14, GREEN_TEXT, true, FONT_CN, "ctr", "ctr");
    const size = fitFontSize(p.text, 10.9, rowH - 0.2, 17, 12);
    s.text(1.55, y + 0.1, 10.9, rowH - 0.2, p.text, size, BODY, false, FONT_CN, "l", "ctr", 1.25);
    y += rowH + gap;
  }
  noteStrip(s, slide, bottom, noteH || 0.75);
}

function renderConcept(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const top = 1.8, bottom = 6.85;
  const noteH = slide.note ? 0.75 : 0;
  let y = top;
  if (slide.explanation) {
    const exp = slide.explanation.slice(0, 170);
    const eSize = fitFontSize(exp, 12.0, 1.25, 15, 11.5);
    const eH = Math.min(1.3, Math.max(0.55, (Math.ceil(textWidthEm(exp) / ((12.0 * 72) / eSize)) * eSize * 1.35) / 72));
    s.text(0.57, y, 12.2, eH, exp, eSize, BODY, false, FONT_CN, "l", "t", 1.35);
    y += eH + 0.28;
  }
  const midBottom = bottom - noteH - (slide.note ? 0.18 : 0);
  const colH = midBottom - y;
  if (slide.example && colH > 0.6) {
    const ex = slide.example.slice(0, 150);
    s.rect(0.55, y, 6.0, colH, BRAND_50, BRAND_100, true, 0.1);
    label(s, 0.85, y + 0.16, "具体例子");
    const xSize = fitFontSize(ex, 5.4, colH - 0.6, 14, 10.5);
    s.text(0.85, y + 0.5, 5.4, colH - 0.65, ex, xSize, BODY, false, FONT_CN, "l", "t", 1.3);
  }
  const pts = (slide.points ?? []).slice(0, 4);
  if (pts.length && colH > 0.6) {
    const px = slide.example ? 6.85 : 0.55;
    const pw = slide.example ? 5.95 : 12.25;
    const gap = 0.16;
    const rowH = Math.min(1.05, (colH - gap * (pts.length - 1)) / pts.length);
    let py = y;
    pts.forEach((p, i) => {
      const size = fitFontSize(p.text, pw - 0.6, rowH, 14, 10.5);
      s.rect(px, py + 0.03, 0.36, 0.36, BRAND_100, null, true, 0.25);
      s.text(px, py + 0.03, 0.36, 0.36, String(i + 1), 12, BRAND_DARK, true, FONT_CN, "ctr", "ctr");
      s.text(px + 0.55, py, pw - 0.55, rowH, p.text, size, p.highlight ? BRAND_DARK : BODY, Boolean(p.highlight), FONT_CN, "l", "ctr", 1.25);
      py += rowH + gap;
    });
  }
  noteStrip(s, slide, bottom, noteH || 0.75, AMBER_BG, AMBER_BORDER, AMBER_TEXT);
}

function codeBox(s: S, x: number, y: number, w: number, h: number, code: { language?: string; content: string }, maxLines = 14, maxChars = 70): void {
  const lines = code.content.split("\n").slice(0, maxLines).map((ln) => ln.slice(0, maxChars));
  const codeText = lines.join("\n");
  s.rect(x, y, w, h, CODE_BG, null, true, 0.06);
  s.rect(x, y, w, 0.42, CODE_HEAD, null, true, 0.06);
  s.rect(x, y + 0.21, w, 0.21, CODE_HEAD);
  ["FB7185", "FBBF24", "34D399"].forEach((c, i) => s.oval(x + 0.22 + i * 0.26, y + 0.14, 0.14, 0.14, c));
  s.text(x + 1.15, y + 0.06, w - 1.4, 0.3, code.language || "code", 10.5, MUTED, false, FONT_CODE);
  const innerW = w - 0.6, innerH = h - 0.75;
  const maxLineEm = Math.max(1, ...lines.map(textWidthEm));
  const sizeW = (innerW * 72) / Math.max(0.1, maxLineEm);
  const sizeH = ((innerH * 72) / Math.max(1, lines.length)) / 1.25;
  const cSize = Math.max(8.5, Math.min(13.5, sizeW, sizeH));
  s.code(x + 0.3, y + 0.58, innerW, innerH, codeText, cSize);
}

function outH(output: string): number {
  return 0.55 + 0.24 * Math.min(6, output.split("\n").length);
}

function outputBox(s: S, x: number, y: number, w: number, h: number, output: string): void {
  s.rect(x, y, w, h, GREEN_BG, GREEN_BORDER, true, 0.1);
  s.text(x + 0.25, y + 0.1, w - 0.5, 0.28, "运行结果", 11, GREEN_TEXT, true);
  const outLines = output.split("\n").slice(0, 6);
  const outText = outLines.map((ln) => ln.slice(0, 70)).join("\n");
  const oEm = Math.max(1, ...outLines.map(textWidthEm));
  const oSize = Math.max(8.5, Math.min(12.5, ((w - 0.5) * 72) / oEm, ((h - 0.5) * 72) / outLines.length / 1.25));
  s.code(x + 0.25, y + 0.42, w - 0.5, h - 0.5, outText, oSize, true);
}

function renderCode(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const top = 1.8, bottom = 6.9;
  const leftX = 0.55, leftW = 4.5;
  let y = top;
  if (slide.explanation) {
    const exp = slide.explanation.slice(0, 160);
    const eSize = fitFontSize(exp, leftW, 1.1, 13.5, 10.5);
    const eH = Math.min(1.1, Math.max(0.45, (Math.ceil(textWidthEm(exp) / ((leftW * 72) / eSize)) * eSize * 1.3) / 72));
    s.text(leftX, y, leftW, eH, exp, eSize, MUTED, false, FONT_CN, "l", "t", 1.3);
    y += eH + 0.2;
  }
  const items: SlidePoint[] = (slide.steps ?? []).slice(0, 6).length ? (slide.steps ?? []).slice(0, 6) : (slide.points ?? []).slice(0, 3);
  const remain = bottom - y;
  if (items.length && remain > 0.4) {
    const gap = 0.12;
    const rowH = Math.min(0.95, (remain - gap * (items.length - 1)) / items.length);
    for (const [i, p] of items.entries()) {
      const size = fitFontSize(p.text, leftW - 0.45, rowH, 12.5, 9.5);
      s.rect(leftX, y + 0.02, 0.3, 0.3, BRAND_100, null, true, 0.25);
      s.text(leftX, y + 0.02, 0.3, 0.3, String(i + 1), 10.5, BRAND_DARK, true, FONT_CN, "ctr", "ctr");
      s.text(leftX + 0.45, y, leftW - 0.45, rowH, p.text, size, p.highlight ? BRAND_DARK : BODY, Boolean(p.highlight), FONT_CN, "l", "t", 1.22);
      y += rowH + gap;
    }
  }
  const code = slide.code;
  if (!code) return;
  const rx = 5.45, rw = 7.33;
  const hasOutput = Boolean(code.output);
  const oh = hasOutput ? outH(code.output!) : 0;
  const boxH = bottom - top - oh - (hasOutput ? 0.2 : 0);
  codeBox(s, rx, top, rw, boxH, code);
  if (hasOutput) outputBox(s, rx, top + boxH + 0.2, rw, oh, code.output!);
}

function renderResult(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const top = 1.8, bottom = 6.85;
  const code = slide.code;
  const codeH = code ? 2.2 : 0;
  if (code) codeBox(s, 0.55, top, 12.25, codeH, code, 8);
  const y = top + codeH + (code ? 0.25 : 0);
  const remain = bottom - y;
  if (code && code.output) outputBox(s, 0.55, y, 5.6, remain, code.output);
  const px = code && code.output ? 6.45 : 0.55;
  const pw = code && code.output ? 6.35 : 12.25;
  let yy = y;
  if (slide.explanation) {
    const eSize = fitFontSize(slide.explanation.slice(0, 100), pw, 0.6, 13, 10.5);
    s.text(px, yy, pw, 0.6, slide.explanation.slice(0, 100), eSize, MUTED, false, FONT_CN, "l", "t", 1.25);
    yy += 0.65;
  }
  const pts = (slide.points ?? []).slice(0, 4);
  const rem2 = bottom - yy;
  if (pts.length && rem2 > 0.3) {
    const gap = 0.12;
    const rowH = Math.min(0.9, (rem2 - gap * (pts.length - 1)) / pts.length);
    for (const [i, p] of pts.entries()) {
      const size = fitFontSize(p.text, pw - 0.45, rowH, 13, 10);
      s.rect(px, yy + 0.02, 0.3, 0.3, BRAND_100, null, true, 0.25);
      s.text(px, yy + 0.02, 0.3, 0.3, String(i + 1), 10.5, BRAND_DARK, true, FONT_CN, "ctr", "ctr");
      s.text(px + 0.45, yy, pw - 0.45, rowH, p.text, size, BODY, false, FONT_CN, "l", "t", 1.22);
      yy += rowH + gap;
    }
  }
}

function renderCase(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const top = 1.8, bottom = 6.85;
  let y = top;
  if (slide.scenario) {
    const sc = slide.scenario.slice(0, 120);
    s.rect(0.55, y, 12.25, 0.85, BRAND_50, BRAND_100, true, 0.12);
    label(s, 0.85, y + 0.1, "案例背景");
    const size = fitFontSize(sc, 10.6, 0.5, 13, 10);
    s.text(2.3, y + 0.08, 10.2, 0.7, sc, size, BODY, false, FONT_CN, "l", "ctr", 1.2);
    y += 1.05;
  } else if (slide.example && !slide.code) {
    const ex = slide.example.slice(0, 160);
    const exH = 1.3;
    s.rect(0.55, y, 12.25, exH, LIGHT, LINE, true, 0.1);
    label(s, 0.85, y + 0.12, "案例材料");
    const size = fitFontSize(ex, 11.3, exH - 0.5, 13.5, 10.5);
    s.text(0.85, y + 0.45, 11.3, exH - 0.55, ex, size, BODY, false, FONT_CN, "l", "t", 1.3);
    y += exH + 0.25;
  }
  const code = slide.code;
  let rx: number, rw: number;
  if (code) {
    const hasOutput = Boolean(code.output);
    const oh = hasOutput ? outH(code.output!) : 0;
    const boxH = bottom - y - oh - (hasOutput ? 0.18 : 0);
    codeBox(s, 0.55, y, 7.0, boxH, code, 10);
    if (hasOutput) outputBox(s, 0.55, y + boxH + 0.18, 7.0, oh, code.output!);
    rx = 7.85; rw = 4.95;
  } else {
    rx = 0.55; rw = 12.25;
  }
  const pts = (slide.points ?? []).slice(0, 4);
  const noteH = slide.note ? 0.8 : 0;
  const avail = bottom - y - noteH - (slide.note ? 0.15 : 0);
  if (pts.length && avail > 0.3) {
    const gap = 0.14;
    const rowH = Math.min(1.0, (avail - gap * (pts.length - 1)) / pts.length);
    let yy = y;
    for (const p of pts) {
      const size = fitFontSize(p.text, rw - 0.45, rowH, 13, 10);
      s.oval(rx + 0.03, yy + 0.1, 0.12, 0.12, BRAND);
      s.text(rx + 0.32, yy, rw - 0.32, rowH, p.text, size, p.highlight ? BRAND_DARK : BODY, Boolean(p.highlight), FONT_CN, "l", "t", 1.25);
      yy += rowH + gap;
    }
  }
  if (slide.note) {
    const note = ("知识小结：" + slide.note).slice(0, 110);
    s.rect(rx, bottom - noteH, rw, noteH, AMBER_BG, AMBER_BORDER, true, 0.12);
    const nSize = fitFontSize(note, rw - 0.5, noteH - 0.2, 12, 9.5);
    s.text(rx + 0.25, bottom - noteH + 0.1, rw - 0.5, noteH - 0.2, note, nSize, AMBER_TEXT, false, FONT_CN, "l", "ctr", 1.2);
  }
}

function renderCompare(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const cmp = slide.compare;
  if (!cmp || !cmp.rows.length) {
    renderBullets(s, slide, page, total, deckTitle);
    return;
  }
  const top = 1.9, bottom = 6.85;
  const noteH = slide.note ? 0.75 : 0;
  const rows = cmp.rows.slice(0, 5);
  const headH = 0.6;
  const avail = bottom - top - noteH - (slide.note ? 0.15 : 0) - headH;
  const rowH = Math.min(0.95, avail / rows.length);
  const ax = 0.55, aw = 2.5;
  const bw = (12.25 - aw - 0.2) / 2;
  const bx = ax + aw + 0.1;
  const cx = bx + bw + 0.1;
  s.rect(ax, top, aw, headH, LIGHT, null, true, 0.1);
  s.text(ax, top, aw, headH, "对比维度", 13, MUTED, true, FONT_CN, "ctr", "ctr");
  s.rect(bx, top, bw, headH, BRAND, null, true, 0.1);
  s.text(bx, top, bw, headH, cmp.a_name.slice(0, 20), 14, WHITE, true, FONT_CN, "ctr", "ctr");
  s.rect(cx, top, bw, headH, VIOLET, null, true, 0.1);
  s.text(cx, top, bw, headH, cmp.b_name.slice(0, 20), 14, WHITE, true, FONT_CN, "ctr", "ctr");
  let y = top + headH + 0.12;
  for (const r of rows) {
    s.rect(ax, y, aw, rowH - 0.1, LIGHT, LINE, true, 0.1);
    const aSize = fitFontSize(r.aspect, aw - 0.3, rowH - 0.25, 12.5, 9.5);
    s.text(ax + 0.15, y, aw - 0.3, rowH - 0.1, r.aspect, aSize, INK, true, FONT_CN, "ctr", "ctr", 1.15);
    for (const [x, w, txt] of [[bx, bw, r.a], [cx, bw, r.b]] as [number, number, string][]) {
      s.rect(x, y, w, rowH - 0.1, WHITE, LINE, true, 0.1);
      const tSize = fitFontSize(txt, w - 0.4, rowH - 0.25, 12.5, 9.5);
      s.text(x + 0.2, y, w - 0.4, rowH - 0.1, txt, tSize, BODY, false, FONT_CN, "l", "ctr", 1.2);
    }
    y += rowH;
  }
  noteStrip(s, slide, bottom, noteH || 0.75);
}

function renderFlow(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const steps = (slide.flow ?? []).slice(0, 5);
  if (!steps.length) {
    renderBullets(s, slide, page, total, deckTitle);
    return;
  }
  const top = 1.8, bottom = 6.85;
  let y = top;
  if (slide.explanation) {
    const eSize = fitFontSize(slide.explanation.slice(0, 100), 12.2, 0.6, 14, 11);
    s.text(0.57, y, 12.2, 0.6, slide.explanation.slice(0, 100), eSize, MUTED, false, FONT_CN, "l", "t", 1.25);
    y += 0.75;
  }
  const noteH = slide.note ? 0.75 : 0;
  const cardTop = y + 0.3;
  const cardH = Math.min(3.0, bottom - noteH - (slide.note ? 0.2 : 0) - cardTop);
  const n = steps.length;
  const gap = 0.45;
  const cardW = (12.25 - gap * (n - 1)) / n;
  steps.forEach((st, i) => {
    const x = 0.55 + i * (cardW + gap);
    s.rect(x, cardTop, cardW, cardH, LIGHT, LINE, true, 0.1);
    s.rect(x, cardTop, cardW, 0.07, BRAND, null, true, 0.5);
    s.oval(x + cardW / 2 - 0.26, cardTop + 0.3, 0.52, 0.52, BRAND);
    s.text(x + cardW / 2 - 0.26, cardTop + 0.3, 0.52, 0.52, String(i + 1), 16, WHITE, true, FONT_CN, "ctr", "ctr");
    const lSize = fitFontSize(st.label, cardW - 0.4, 0.6, 15, 11);
    s.text(x + 0.2, cardTop + 1.0, cardW - 0.4, 0.6, st.label, lSize, INK, true, FONT_CN, "ctr", "t", 1.15);
    if (st.desc) {
      const dSize = fitFontSize(st.desc, cardW - 0.4, cardH - 1.8, 12, 9.5);
      s.text(x + 0.2, cardTop + 1.65, cardW - 0.4, cardH - 1.8, st.desc, dSize, MUTED, false, FONT_CN, "ctr", "t", 1.25);
    }
    if (i < n - 1) {
      s.text(x + cardW + 0.02, cardTop + cardH / 2 - 0.25, gap - 0.04, 0.5, "→", 18, BRAND, true, FONT_CN, "ctr", "ctr");
    }
  });
  noteStrip(s, slide, bottom, noteH || 0.75);
}

function renderMistakes(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const ms = (slide.mistakes ?? []).slice(0, 4);
  if (!ms.length) {
    renderBullets(s, slide, page, total, deckTitle);
    return;
  }
  const top = 1.9, bottom = 6.85;
  const noteH = slide.note ? 0.75 : 0;
  const avail = bottom - top - noteH - (slide.note ? 0.15 : 0);
  const gap = 0.25;
  const rowH = Math.min(1.6, (avail - gap * (ms.length - 1)) / ms.length);
  let y = top;
  for (const m of ms) {
    const ww = 4.2, fw = 4.2;
    const wx = 0.55, fx = 5.05, wx2 = 9.45;
    s.rect(wx, y, ww, rowH, RED_BG, RED_BORDER, true, 0.1);
    s.text(wx + 0.2, y + 0.1, ww - 0.4, 0.26, "✕ 错误写法", 10.5, RED_TEXT, true);
    const wSize = fitFontSize(m.wrong, ww - 0.4, rowH - 0.5, 12, 9, 1.2);
    s.text(wx + 0.2, y + 0.42, ww - 0.4, rowH - 0.5, m.wrong, wSize, RED_TEXT, false, FONT_CODE, "l", "t", 1.2);
    s.text(wx + ww, y + rowH / 2 - 0.25, fx - wx - ww, 0.5, "→", 14, MUTED, true, FONT_CN, "ctr", "ctr");
    s.rect(fx, y, fw, rowH, GREEN_BG, GREEN_BORDER, true, 0.1);
    s.text(fx + 0.2, y + 0.1, fw - 0.4, 0.26, "✓ 正确写法", 10.5, GREEN_TEXT, true);
    const fSize = fitFontSize(m.fix, fw - 0.4, rowH - 0.5, 12, 9, 1.2);
    s.text(fx + 0.2, y + 0.42, fw - 0.4, rowH - 0.5, m.fix, fSize, GREEN_TEXT, false, FONT_CODE, "l", "t", 1.2);
    const whyW = 12.8 - wx2;
    s.text(wx2, y + 0.05, whyW, 0.26, "原因", 10.5, MUTED, true);
    const ySize = fitFontSize(m.why, whyW, rowH - 0.4, 11, 8.5);
    s.text(wx2, y + 0.35, whyW, rowH - 0.4, m.why, ySize, BODY, false, FONT_CN, "l", "t", 1.25);
    y += rowH + gap;
  }
  noteStrip(s, slide, bottom, noteH || 0.75, AMBER_BG, AMBER_BORDER, AMBER_TEXT);
}

function renderExercise(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const points = (slide.points ?? []).slice(0, 4);
  const top = 1.85, bottom = 6.85;
  const noteH = slide.note ? 0.85 : 0;
  const avail = bottom - top - noteH - (slide.note ? 0.2 : 0);
  const n = Math.max(1, points.length);
  const gap = 0.22;
  const rowH = Math.min(1.15, (avail - gap * (n - 1)) / n);
  let y = top;
  points.forEach((p, i) => {
    s.rect(0.55, y, 12.25, rowH, BRAND_50, BRAND_100, true, 0.12);
    s.text(0.85, y, 1.3, rowH, `任务 ${i + 1}`, 15, BRAND, true, FONT_CN, "l", "ctr");
    const size = fitFontSize(p.text, 10.3, rowH - 0.2, 15.5, 11);
    s.text(2.25, y + 0.1, 10.3, rowH - 0.2, p.text, size, BODY, false, FONT_CN, "l", "ctr", 1.25);
    y += rowH + gap;
  });
  if (slide.note) {
    const note = ("提示：" + slide.note).slice(0, 110);
    s.rect(0.55, bottom - noteH, 12.25, noteH, AMBER_BG, AMBER_BORDER, true, 0.12);
    const nSize = fitFontSize(note, 11.6, noteH - 0.2, 13.5, 10);
    s.text(0.85, bottom - noteH + 0.1, 11.6, noteH - 0.2, note, nSize, AMBER_TEXT, false, FONT_CN, "l", "ctr");
  }
}

function renderAnswer(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const sols = (slide.solutions ?? []).slice(0, 4);
  if (!sols.length) {
    renderBullets(s, slide, page, total, deckTitle);
    return;
  }
  const top = 1.85, bottom = 6.85;
  const noteH = slide.note ? 0.7 : 0;
  const avail = bottom - top - noteH - (slide.note ? 0.15 : 0);
  const n = sols.length;
  const cols = n > 2 ? 2 : 1;
  const rows = Math.ceil(n / cols);
  const gap = 0.22;
  const rowH = (avail - gap * (rows - 1)) / rows;
  const cardW = (12.25 - (cols === 2 ? gap : 0)) / cols;
  sols.forEach((sol, i) => {
    const r = Math.floor(i / cols), c = i % cols;
    const x = 0.55 + c * (cardW + gap);
    const y = top + r * (rowH + gap);
    s.rect(x, y, cardW, rowH, LIGHT, LINE, true, 0.1);
    s.rect(x + 0.25, y + 0.16, 0.62, 0.36, BRAND, null, true, 0.3);
    s.text(x + 0.25, y + 0.16, 0.62, 0.36, `Q${i + 1}`, 11, WHITE, true, FONT_CN, "ctr", "ctr");
    const qSize = fitFontSize(sol.q, cardW - 1.3, 0.45, 13, 10);
    s.text(x + 1.05, y + 0.14, cardW - 1.3, 0.45, sol.q, qSize, INK, true, FONT_CN, "l", "t", 1.15);
    const aSize = fitFontSize(sol.a, cardW - 0.6, 0.6, 12.5, 9.5);
    s.text(x + 0.3, y + 0.62, cardW - 0.6, 0.6, "答案：" + sol.a, aSize, GREEN_TEXT, true, FONT_CN, "l", "t", 1.2);
    const whyH = rowH - 1.3;
    if (whyH > 0.25 && sol.why) {
      const wSize = fitFontSize(sol.why, cardW - 0.6, whyH, 11, 8.5);
      s.text(x + 0.3, y + 1.28, cardW - 0.6, whyH, "解析：" + sol.why, wSize, MUTED, false, FONT_CN, "l", "t", 1.25);
    }
  });
  noteStrip(s, slide, bottom, noteH || 0.7);
}

function renderSummary(s: S, slide: Slide, page: number, total: number, deckTitle: string): void {
  header(s, slide.title, page, total, deckTitle);
  const points = (slide.points ?? []).slice(0, 6);
  if (!points.length) return;
  const top = 1.85, bottom = 6.85;
  const cols = 2;
  const rows = Math.ceil(points.length / cols);
  const gap = 0.3;
  const cardW = (12.25 - gap) / cols;
  const cardH = Math.min(1.5, (bottom - top - gap * (rows - 1)) / rows);
  points.forEach((p, i) => {
    const r = Math.floor(i / cols), c = i % cols;
    const x = 0.55 + c * (cardW + gap);
    const y = top + r * (cardH + gap);
    s.rect(x, y, cardW, cardH, LIGHT, LINE, true, 0.12);
    s.oval(x + 0.25, y + cardH / 2 - 0.21, 0.42, 0.42, BRAND);
    s.text(x + 0.25, y + cardH / 2 - 0.21, 0.42, 0.42, String(i + 1), 13, WHITE, true, FONT_CN, "ctr", "ctr");
    const size = fitFontSize(p.text, cardW - 1.0, cardH - 0.3, 15, 11);
    s.text(x + 0.85, y + 0.15, cardW - 1.05, cardH - 0.3, p.text, size, p.highlight ? BRAND_DARK : BODY, Boolean(p.highlight), FONT_CN, "l", "ctr", 1.25);
  });
}

const RENDERERS: Record<string, (s: S, slide: Slide, page: number, total: number, deckTitle: string) => void> = {
  intro: renderIntro,
  objectives: renderObjectives,
  concept: renderConcept,
  result: renderResult,
  case: renderCase,
  compare: renderCompare,
  flow: renderFlow,
  mistakes: renderMistakes,
  answer: renderAnswer,
  summary: renderSummary,
  exercise: renderExercise
};

function slideXml(shapes: SlideShapes): string {
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>${shapes.parts.join("")}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>`;
}

const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();

function crc32(bytes: Uint8Array): number {
  let c = 0xffffffff;
  for (const b of bytes) c = CRC_TABLE[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function zipStore(files: { name: string; data: Uint8Array }[]): Uint8Array {
  const chunks: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;
  for (const f of files) {
    const name = new TextEncoder().encode(f.name);
    const crc = crc32(f.data);
    const local = new Uint8Array(30 + name.length);
    const lv = new DataView(local.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true);
    lv.setUint16(6, 0, true);
    lv.setUint16(8, 0, true);
    lv.setUint16(10, 0, true);
    lv.setUint16(12, 0, true);
    lv.setUint32(14, crc, true);
    lv.setUint32(18, f.data.length, true);
    lv.setUint32(22, f.data.length, true);
    lv.setUint16(26, name.length, true);
    lv.setUint16(28, 0, true);
    local.set(name, 30);
    chunks.push(local, f.data);
    const cen = new Uint8Array(46 + name.length);
    const cv = new DataView(cen.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint16(8, 0, true);
    cv.setUint16(10, 0, true);
    cv.setUint16(12, 0, true);
    cv.setUint16(14, 0, true);
    cv.setUint32(16, crc, true);
    cv.setUint32(20, f.data.length, true);
    cv.setUint32(24, f.data.length, true);
    cv.setUint16(28, name.length, true);
    cv.setUint16(30, 0, true);
    cv.setUint16(32, 0, true);
    cv.setUint16(34, 0, true);
    cv.setUint16(36, 0, true);
    cv.setUint32(38, 0, true);
    cv.setUint32(42, offset, true);
    cen.set(name, 46);
    central.push(cen);
    offset += local.length + f.data.length;
  }
  const centralSize = central.reduce((a, c) => a + c.length, 0);
  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(4, 0, true);
  ev.setUint16(6, 0, true);
  ev.setUint16(8, files.length, true);
  ev.setUint16(10, files.length, true);
  ev.setUint32(12, centralSize, true);
  ev.setUint32(16, offset, true);
  ev.setUint16(20, 0, true);
  const all = [...chunks, ...central, eocd];
  const total = all.reduce((a, c) => a + c.length, 0);
  const out = new Uint8Array(total);
  let pos = 0;
  for (const c of all) {
    out.set(c, pos);
    pos += c.length;
  }
  return out;
}

const XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';

function themeXml(): string {
  const fills = ["<a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill>", "<a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill>", "<a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill>"].join("");
  const lns = ["<a:ln w=\"6350\"><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:ln>", "<a:ln w=\"12700\"><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:ln>", "<a:ln w=\"19050\"><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:ln>"].join("");
  const effects = ["<a:effectStyle><a:effectLst/></a:effectStyle>", "<a:effectStyle><a:effectLst/></a:effectStyle>", "<a:effectStyle><a:effectLst/></a:effectStyle>"].join("");
  const bg = ["<a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill>", "<a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill>", "<a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill>"].join("");
  return `${XML_HEAD}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Zhike"><a:themeElements><a:clrScheme name="Zhike"><a:dk1><a:srgbClr val="1E293B"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="334155"/></a:dk2><a:lt2><a:srgbClr val="F8FAFC"/></a:lt2><a:accent1><a:srgbClr val="4F46E5"/></a:accent1><a:accent2><a:srgbClr val="7C3AED"/></a:accent2><a:accent3><a:srgbClr val="22D3EE"/></a:accent3><a:accent4><a:srgbClr val="34D399"/></a:accent4><a:accent5><a:srgbClr val="FBBF24"/></a:accent5><a:accent6><a:srgbClr val="FB7185"/></a:accent6><a:hlink><a:srgbClr val="4F46E5"/></a:hlink><a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink></a:clrScheme><a:fontScheme name="Zhike"><a:majorFont><a:latin typeface="Microsoft YaHei"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Microsoft YaHei"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="Zhike"><a:fillStyleLst>${fills}</a:fillStyleLst><a:lnStyleLst>${lns}</a:lnStyleLst><a:effectStyleLst>${effects}</a:effectStyleLst><a:bgFillStyleLst>${bg}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>`;
}

export function buildPptx(deck: DeckContent): Uint8Array {
  const total = deck.slides.length;
  const enc = new TextEncoder();
  const files: { name: string; data: Uint8Array }[] = [];
  const slideIds: string[] = [];
  const slideRels: string[] = [];
  const overrides: string[] = [];

  deck.slides.forEach((slide, i) => {
    const s = new SlideShapes();
    let layout = slide.layout;
    if (i === 0) layout = "cover";
    if (layout === "cover") renderCover(s, slide, deck);
    else if (layout === "code" && slide.code) renderCode(s, slide, i + 1, total, deck.title);
    else if (RENDERERS[layout]) RENDERERS[layout](s, slide, i + 1, total, deck.title);
    else renderBullets(s, slide, i + 1, total, deck.title);
    const n = i + 1;
    files.push({ name: `ppt/slides/slide${n}.xml`, data: enc.encode(slideXml(s)) });
    files.push({
      name: `ppt/slides/_rels/slide${n}.xml.rels`,
      data: enc.encode(`${XML_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>`)
    });
    slideIds.push(`<p:sldId id="${256 + i}" r:id="rId${n + 1}"/>`);
    slideRels.push(`<Relationship Id="rId${n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide${n}.xml"/>`);
    overrides.push(`<Override PartName="/ppt/slides/slide${n}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>`);
  });

  files.unshift({
    name: "[Content_Types].xml",
    data: enc.encode(`${XML_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>${overrides.join("")}</Types>`)
  });
  files.push({
    name: "_rels/.rels",
    data: enc.encode(`${XML_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/></Relationships>`)
  });
  files.push({
    name: "ppt/presentation.xml",
    data: enc.encode(`${XML_HEAD}<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>${slideIds.join("")}</p:sldIdLst><p:sldSz cx="${SLIDE_W}" cy="${SLIDE_H}"/><p:notesSz cx="${SLIDE_H}" cy="${SLIDE_W}"/></p:presentation>`)
  });
  files.push({
    name: "ppt/_rels/presentation.xml.rels",
    data: enc.encode(`${XML_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>${slideRels.join("")}<Relationship Id="rId${total + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/></Relationships>`)
  });
  files.push({
    name: "ppt/slideMasters/slideMaster1.xml",
    data: enc.encode(`${XML_HEAD}<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>`)
  });
  files.push({
    name: "ppt/slideMasters/_rels/slideMaster1.xml.rels",
    data: enc.encode(`${XML_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>`)
  });
  files.push({
    name: "ppt/slideLayouts/slideLayout1.xml",
    data: enc.encode(`${XML_HEAD}<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1"><p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>`)
  });
  files.push({
    name: "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
    data: enc.encode(`${XML_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>`)
  });
  files.push({ name: "ppt/theme/theme1.xml", data: enc.encode(themeXml()) });

  return zipStore(files);
}