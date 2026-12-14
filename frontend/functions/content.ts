import {
  CODE_LINE_CAPS,
  FLOW_CAP,
  MISTAKE_CAP,
  POINT_CAPS,
  ROW_CAP,
  SOLUTION_CAP,
  STEP_CAPS,
} from "./limits.ts";
import type {
  ChatJson,
  CompareRow,
  CompareSpec,
  CoverTheme,
  DeckContent,
  FlowStep,
  Mistake,
  Outline,
  OutlineSlide,
  Slide,
  SlideCode,
  SlideLayout,
  SlidePoint,
  Solution,
} from "./types.ts";

// 单条文本的硬上限：超出会被截断，PPTX 排版器据此保证投影可读。
// 与 backend/app/schemas.py 的 TEXT_LIMITS 保持一致。
export const TEXT_LIMITS: Record<string, number> = {
  explanation: 170,
  scenario: 160,
  example: 150,
  note: 100,
  tagline: 60,
  en_title: 60,
  category: 20,
  level: 20,
  subtitle: 80,
};

const TRUNCATED = "…";
const CODE_MAX_LINES = 14;
const CODE_MAX_LINE_CHARS = 70;
const OUTPUT_MAX_LINES = 6;
const OUTPUT_MAX_LINE_CHARS = 70;

function clipLines(text: string, maxLines: number, maxChars: number): string {
  return text.split("\n").slice(0, maxLines).map((line) => line.slice(0, maxChars)).join("\n");
}

function clampText(value: string, limit: number): string {
  return value.length > limit ? value.slice(0, limit - 1).trimEnd() + TRUNCATED : value;
}

export const OUTLINE_SYSTEM = `你是一名资深教学设计师（有十年一线课堂经验），负责为教师规划一节真正能站上讲台使用的教学课件大纲。
分析教师输入，提取：课程主题、学科类别、教学对象、学生基础、教学目标、教学难度。
如果教师未指定学生水平，默认按零基础学生设计。

输出严格的 JSON（不要输出任何其他文字、不要用 markdown 代码块），结构如下：
{
  "title": "课程标题（简洁有吸引力，不超过20字）",
  "subtitle": "副标题（一句话说明课程定位，可省略）",
  "audience": "教学对象（如：零基础学生 / 初中二年级学生）",
  "goals": ["教学目标1", "教学目标2", "教学目标3"],
  "slides": [
    {"title": "页面标题", "purpose": "本页要让学生学会什么（具体到知识点）", "layout": "见下方模板列表"}
  ]
}

可用 layout（每页按教学功能选择最合适的一个）：
- cover：封面（第 1 页必须）
- intro：情境导入（用生活场景/问题引出本课，1 页）
- objectives：学习目标（1 页，可并入 intro 之后）
- concept：概念讲解页（一个核心概念：定义 + 通俗解释 + 具体例子 + 知识要点）
- code：代码讲解页（一段代码 + 逐行解析 + 真实运行结果），编程课专用
- result：运行结果分析页（展示输出并解释为什么是这个结果），编程课专用
- case：完整案例页（真实小案例：场景 + 代码/材料 + 分析 + 知识小结）
- compare：对比页（两个概念/写法的对照表 + 适用场景）
- flow：流程页（步骤化过程，如执行流程、解题步骤、历史事件脉络）
- mistakes：常见错误页（错误示例 + 正确写法 + 原因），编程/理科适用
- exercise：课堂练习页（2~4 道具体题目）
- answer：答案解析页（逐题给出答案 + 解析思路）
- summary：课程总结页（最后 1 页必须）
- bullets：通用要点页（仅在以上模板都不合适时使用，尽量少用）

大纲要求：
1. 总页数 10~16 页。结构遵循「导入 → 知识讲解（由浅入深）→ 实例演示 → 深入理解 → 课堂练习 → 答案解析 → 总结」，但必须按学科自适应：
   - 编程课：concept 讲语法 → code 逐行讲 → result 分析输出 → case 综合案例 → compare 辨析易混写法 → mistakes 常见错误 → exercise → answer → summary。
   - 数学课：intro 生活情境 → concept 定义与直观例子 → flow 解题步骤 → case 例题精讲 → compare 易混概念 → mistakes 典型错解 → exercise → answer → summary。
   - 物理/科学课：intro 现象观察 → concept 原理 → flow 过程分析 → case 实例计算或解释 → compare 对照 → exercise → answer → summary。
   - 历史/人文课：intro 时代背景 → flow 时间脉络 → concept 核心事件/人物 → case 史料分析 → compare 观点对照 → exercise 思考题 → answer → summary。
   不要机械套用同一结构；页数分配向「知识讲解 + 实例」倾斜（合计不少于一半）。
2. 第 1 页 cover，最后 1 页 summary；exercise 与 answer 必须成对出现且 answer 紧跟 exercise。
3. 一页只讲一个知识点，页面标题不超过 20 字，标题要体现教学内容（如「print() 的基本语法」而非「语法介绍」）。
4. 每页 purpose 写清学生学完本页应能做什么，禁止空话（如「了解相关知识」）。
5. 内容深度匹配学生基础：零基础课程从直观例子入手，术语必须随后解释。`;

export const CONTENT_SYSTEM = `你是一名资深教师兼课件撰稿人。根据给定大纲，为每一页撰写可以直接投影上课的真实教学内容——不是大纲复述，而是把知识讲明白的讲授材料。

输出严格的 JSON（不要输出任何其他文字、不要用 markdown 代码块）。slides 数量、顺序、layout 必须与大纲完全一致。

字段形状约定（严格遵守，数组元素必须是对象而不是字符串）：
- title：每一页都必须输出页面标题（≤20字，与大纲中该页标题保持一致），封面之外的页面同样必填
- points / steps：[{"text": "文字", "highlight": true或false}]（highlight 可省略）
- code：{"language": "python", "content": "代码原文", "output": "运行结果"}
- flow：[{"label": "步骤名", "desc": "步骤说明"}]
- compare：{"a_name": "名称A", "b_name": "名称B", "rows": [{"aspect": "维度", "a": "A的表现", "b": "B的表现"}]}
- mistakes：[{"wrong": "错误写法", "fix": "正确写法", "why": "原因"}]
- solutions：[{"q": "题目", "a": "答案", "why": "解析"}]
- 其余字段均为字符串；用不到的字段直接省略，不要输出 null。

每页字段按 layout 使用：

【cover】theme（code|math|physics|history|general，按学科选）、title、en_title（英文辅助标题，如 "Python print() Basics"，人文课可省略）、category（学科类别，如「编程入门」）、level（难度，如「零基础」）、tagline（一句话核心介绍，20~40字，说明本课学会什么）。不要 points。
【intro】scenario（80~140字生活场景或引发思考的问题，具体、有画面感）、points（2~3条，每条30~60字：从场景引出的学习问题）、note（可选，一句话点题）。
【objectives】points（3~4条，每条25~50字，用「能……」句式写可检验的学习目标）、note（可选：本课学习路线一句话）。
【concept】explanation（80~150字：核心概念的准确定义 + 通俗类比解释）、example（60~120字：一个具体例子，编程课给小段代码或输入输出描述，数学课给具体数字例子）、points（2~4条知识要点，每条30~70字，讲清细节与边界）、note（可选：知识聚焦/记忆口诀）。
【code】explanation（40~80字：这段代码做什么、为什么这样写）、code{language,content,output}（content 4~12行、每行≤60字符、真实可运行；output 必须与代码逐字符一致）、steps（3~6条逐行/逐块解析，每条30~80字，解释函数名、括号、引号、参数、缩进各自的作用）、note（可选：语法要点提醒）。不要 points。
【result】code{language,content,output}（复现产生该输出的代码）、points（2~4条，每条30~80字：逐条解释输出为什么是这样，对照代码行）、explanation（30~60字总述）。
【case】scenario（50~100字：案例背景/要解决的真实问题）、code{language,content,output}（完整可运行案例代码；非编程课 code 可省略，改用 example 字段放案例材料60~140字）、points（2~4条案例分析，每条30~80字）、note（知识小结：本案例巩固了哪个知识点，30~60字）。
【compare】compare{a_name,b_name,rows:[{aspect,a,b}]}（3~5行对照，aspect 为对比维度≤12字，a/b 各≤40字，内容必须准确体现差异）、note（30~70字：各自适用场景/如何选择）。
【flow】explanation（30~60字总述）、flow（3~5步 [{label≤14字, desc≤60字}]，按真实顺序）、note（可选：关键提醒）。
【mistakes】mistakes（2~3组 [{wrong:错误代码或错误说法≤60字, fix:正确写法≤60字, why:错误原因与后果40~90字}]）、note（可选：避坑口诀）。
【exercise】points（2~4道练习题，每条30~90字，题目具体可作答：编程课写清输入输出要求，数学课给具体数值，人文课给思考方向）、note（完成提示/时间建议）。
【answer】solutions（与上一页练习一一对应 [{q:题目复述≤50字, a:答案≤80字（编程题给正确代码或输出）, why:解析思路40~100字}]）、note（可选：评分要点）。
【summary】points（4~6条，每条20~45字，覆盖本课全部核心知识点，不引入新知识）、note（可选：课后延伸一句话）。
【bullets】points（3~5条，每条30~70字，必须是展开的讲授内容而非标题式短语）、explanation（可选40~80字）、note（可选）。highlight=true 标记最重要的1~2条。

通用要求：
1. 所有中文内容使用简体中文；代码、英文标题除外。
2. 知识必须准确，禁止编造不存在的函数、史实、公式；代码必须真实可运行，output 与代码严格一致（包括引号、空格、换行）。
3. 每页都要有实质教学内容：禁止只有标题或只有空洞口号的页面；禁止多页重复同一段解释或要点。
4. 例子、案例、练习必须互不相同且逐步递进；练习难度匹配教学对象。
5. 字符串与数字输出的区别、引号/括号/缩进的作用等易错细节，必须在 code/steps/mistakes/compare 中至少一处讲透。
6. 文字量按上面各字段区间控制，保证投影可读：单条要点不超过 90 字。
7. 硬性长度上限（超出会被截断，请一次写到位）：explanation ≤170 字、scenario ≤160 字、example ≤150 字、note ≤100 字、tagline ≤60 字；代码最多 14 行且每行 ≤70 字符；运行结果 output 最多 6 行且每行 ≤70 字符。
8. 每页条目数量不得超过版式上限：intro 3 条要点，objectives / concept / result / case / exercise 各 4 条，summary 6 条，bullets 5 条，code 6 条解析，compare 5 行，flow 5 步，mistakes 4 组，answer 4 题（与练习题一一对应）。
9. 每页 title 必填：直接沿用大纲中该页的标题，不要留空、不要改写成「第一部分」这类空泛标题。`;

export const REPAIR_SYSTEM = `你是课件质量审校专家。给定一份课件 JSON 和质检发现的问题列表，请修复问题后输出完整课件 JSON（结构与输入相同：title/subtitle/audience/slides）。

修复规则：
1. 只修改被指出问题的页面（以及为保持练习-答案对应而必须联动的页面），其余页面原样保留。
2. 「内容空洞」页：按该页 layout 的字段要求补写真实教学内容（解释、例子、逐行解析、答案解析等），禁止用口号填充。
3. 「重复」页：改写为不同知识点或不同例子，保持教学递进。
4. 「代码无输出/输出不一致」：补全或修正 output，使其与代码逐字符一致。
5. 「缺练习/缺答案/缺总结」：把最冗余的一页改造为缺失的 layout（exercise/answer/summary），或在不超 18 页前提下新增；answer 必须紧跟 exercise 且逐题对应。
6. 保持每页 layout 合法：cover|intro|objectives|concept|code|result|case|compare|flow|mistakes|exercise|answer|summary|bullets；第 1 页 cover、最后 1 页 summary。
7. 知识准确、代码可运行、简体中文。输出严格 JSON，不要 markdown 代码块、不要其他文字。`;

export class ContentError extends Error {}

const LAYOUTS: readonly string[] = [
  "cover", "bullets", "code", "summary", "exercise",
  "intro", "objectives", "concept", "result", "case",
  "compare", "flow", "mistakes", "answer",
];

const THEMES: readonly string[] = ["code", "math", "physics", "history", "general"];

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function reqStr(v: unknown, field: string): string {
  if (typeof v !== "string") throw new ContentError(`${field}: expected a string`);
  return v;
}

function optStr(v: unknown, field: string): string | undefined {
  if (v === undefined || v === null) return undefined;
  return reqStr(v, field);
}

function strOr(v: unknown, fallback: string, field: string): string {
  if (v === undefined) return fallback;
  return reqStr(v, field);
}

function coerceBool(v: unknown, field: string): boolean {
  if (typeof v === "boolean") return v;
  if (typeof v === "number" && (v === 0 || v === 1)) return v === 1;
  if (typeof v === "string") {
    const s = v.trim().toLowerCase();
    if (["true", "1", "yes", "on", "t", "y"].includes(s)) return true;
    if (["false", "0", "no", "off", "f", "n"].includes(s)) return false;
  }
  throw new ContentError(`${field}: expected a boolean`);
}

function normalizeLayout(v: unknown): SlideLayout {
  if (v === undefined) return "bullets";
  if (typeof v !== "string" || !LAYOUTS.includes(v)) {
    throw new ContentError(`layout: invalid value ${JSON.stringify(v)}`);
  }
  return v as SlideLayout;
}

function normalizePoint(raw: unknown): SlidePoint {
  if (!isRecord(raw)) throw new ContentError("point: expected an object");
  const point: SlidePoint = { text: reqStr(raw.text, "point.text").trim().slice(0, 120) };
  if (raw.highlight !== undefined) point.highlight = coerceBool(raw.highlight, "point.highlight");
  return point;
}

function normalizePointList(raw: unknown, field: string): SlidePoint[] | undefined {
  if (raw === undefined) return undefined;
  if (!Array.isArray(raw)) throw new ContentError(`${field}: expected a list`);
  return raw.map((x) => normalizePoint(typeof x === "string" ? { text: x } : x));
}

function normalizeFlow(raw: unknown): FlowStep[] | undefined {
  if (raw === undefined) return undefined;
  if (!Array.isArray(raw)) throw new ContentError("flow: expected a list");
  return raw.map((x) => {
    const item = typeof x === "string" ? { label: x } : x;
    if (!isRecord(item)) throw new ContentError("flow item: expected an object");
    return {
      label: strOr(item.label, "", "flow.label").trim().slice(0, 80),
      desc: strOr(item.desc, "", "flow.desc").trim().slice(0, 80),
    };
  });
}

function normalizeCode(raw: unknown): SlideCode | undefined {
  if (raw === undefined || raw === null) return undefined;
  const v = typeof raw === "string" ? { language: "python", content: raw } : raw;
  if (!isRecord(v)) throw new ContentError("code: expected an object");
  const code: SlideCode = {
    language: strOr(v.language, "", "code.language"),
    content: clipLines(strOr(v.content, "", "code.content"), CODE_MAX_LINES, CODE_MAX_LINE_CHARS),
  };
  const output = optStr(v.output, "code.output");
  if (output !== undefined) code.output = clipLines(output, OUTPUT_MAX_LINES, OUTPUT_MAX_LINE_CHARS);
  return code;
}

function normalizeCompare(raw: unknown): CompareSpec | undefined {
  if (raw === undefined || raw === null) return undefined;
  if (!isRecord(raw)) throw new ContentError("compare: expected an object");
  let rows: CompareRow[] = [];
  if (raw.rows !== undefined) {
    if (!Array.isArray(raw.rows)) throw new ContentError("compare.rows: expected a list");
    rows = raw.rows.map((r) => {
      if (!isRecord(r)) throw new ContentError("compare row: expected an object");
      return {
        aspect: strOr(r.aspect, "", "row.aspect"),
        a: strOr(r.a, "", "row.a"),
        b: strOr(r.b, "", "row.b"),
      };
    });
  }
  return {
    a_name: strOr(raw.a_name, "", "compare.a_name"),
    b_name: strOr(raw.b_name, "", "compare.b_name"),
    rows,
  };
}

function normalizeMistakes(raw: unknown): Mistake[] | undefined {
  if (raw === undefined) return undefined;
  if (!Array.isArray(raw)) throw new ContentError("mistakes: expected a list");
  return raw.map((m) => {
    if (!isRecord(m)) throw new ContentError("mistake: expected an object");
    return {
      wrong: strOr(m.wrong, "", "mistake.wrong"),
      fix: strOr(m.fix, "", "mistake.fix"),
      why: strOr(m.why, "", "mistake.why"),
    };
  });
}

function normalizeSolutions(raw: unknown): Solution[] | undefined {
  if (raw === undefined) return undefined;
  if (!Array.isArray(raw)) throw new ContentError("solutions: expected a list");
  return raw.map((s) => {
    if (!isRecord(s)) throw new ContentError("solution: expected an object");
    return {
      q: strOr(s.q, "", "solution.q"),
      a: strOr(s.a, "", "solution.a"),
      why: strOr(s.why, "", "solution.why"),
    };
  });
}

function normalizeSlide(raw: unknown): Slide {
  if (!isRecord(raw)) throw new ContentError("slide: expected an object");
  const slide: Slide = {
    layout: normalizeLayout(raw.layout),
    title: strOr(raw.title, "", "slide.title").trim().slice(0, 60),
  };
  const subtitle = optStr(raw.subtitle, "slide.subtitle");
  if (subtitle !== undefined) slide.subtitle = clampText(subtitle, TEXT_LIMITS.subtitle);
  const points = normalizePointList(raw.points, "points");
  if (points !== undefined) slide.points = points;
  const code = normalizeCode(raw.code);
  if (code !== undefined) slide.code = code;
  const explanation = optStr(raw.explanation, "slide.explanation");
  if (explanation !== undefined) slide.explanation = clampText(explanation, TEXT_LIMITS.explanation);
  const note = optStr(raw.note, "slide.note");
  if (note !== undefined) slide.note = clampText(note, TEXT_LIMITS.note);
  if (raw.theme !== undefined && raw.theme !== null) {
    const theme = reqStr(raw.theme, "slide.theme");
    // 模型偶尔会给出枚举外的学科（如 chemistry），这只是封面配色，丢弃即可，
    // 不能因此让整份课件生成失败。
    if (THEMES.includes(theme)) slide.theme = theme as CoverTheme;
  }
  const enTitle = optStr(raw.en_title, "slide.en_title");
  if (enTitle !== undefined) slide.en_title = clampText(enTitle, TEXT_LIMITS.en_title);
  const category = optStr(raw.category, "slide.category");
  if (category !== undefined) slide.category = clampText(category, TEXT_LIMITS.category);
  const level = optStr(raw.level, "slide.level");
  if (level !== undefined) slide.level = clampText(level, TEXT_LIMITS.level);
  const tagline = optStr(raw.tagline, "slide.tagline");
  if (tagline !== undefined) slide.tagline = clampText(tagline, TEXT_LIMITS.tagline);
  const scenario = optStr(raw.scenario, "slide.scenario");
  if (scenario !== undefined) slide.scenario = clampText(scenario, TEXT_LIMITS.scenario);
  const example = optStr(raw.example, "slide.example");
  if (example !== undefined) slide.example = clampText(example, TEXT_LIMITS.example);
  const steps = normalizePointList(raw.steps, "steps");
  if (steps !== undefined) slide.steps = steps;
  const flow = normalizeFlow(raw.flow);
  if (flow !== undefined) slide.flow = flow;
  const compare = normalizeCompare(raw.compare);
  if (compare !== undefined) slide.compare = compare;
  const mistakes = normalizeMistakes(raw.mistakes);
  if (mistakes !== undefined) slide.mistakes = mistakes;
  const solutions = normalizeSolutions(raw.solutions);
  if (solutions !== undefined) slide.solutions = solutions;
  return slide;
}

export function normalizeDeck(raw: unknown): DeckContent {
  if (!isRecord(raw)) throw new ContentError("deck: expected an object");
  if (!Array.isArray(raw.slides)) throw new ContentError("slides: expected a list");
  if (raw.slides.length < 6 || raw.slides.length > 18) {
    throw new ContentError(`slides: expected 6..18 items, got ${raw.slides.length}`);
  }
  const deck: DeckContent = {
    title: strOr(raw.title, "", "deck.title"),
    audience: strOr(raw.audience, "零基础学生", "deck.audience"),
    slides: raw.slides.map(normalizeSlide),
  };
  const subtitle = optStr(raw.subtitle, "deck.subtitle");
  if (subtitle !== undefined) deck.subtitle = subtitle;
  return deck;
}

export function normalizeOutline(raw: unknown): Outline {
  if (!isRecord(raw)) throw new ContentError("outline: expected an object");
  const title = reqStr(raw.title, "outline.title");
  if (!Array.isArray(raw.slides)) throw new ContentError("slides: expected a list");
  if (raw.slides.length < 6 || raw.slides.length > 18) {
    throw new ContentError(`slides: expected 6..18 items, got ${raw.slides.length}`);
  }
  const slides: OutlineSlide[] = raw.slides.map((s) => {
    if (!isRecord(s)) throw new ContentError("outline slide: expected an object");
    return {
      title: reqStr(s.title, "outline slide.title"),
      layout: normalizeLayout(s.layout),
      purpose: strOr(s.purpose, "", "outline slide.purpose"),
    };
  });
  let goals: string[] = [];
  if (raw.goals !== undefined) {
    if (!Array.isArray(raw.goals)) throw new ContentError("goals: expected a list");
    goals = raw.goals.map((g) => reqStr(g, "goal"));
  }
  const outline: Outline = {
    title,
    audience: strOr(raw.audience, "零基础学生", "outline.audience"),
    goals,
    slides,
  };
  const subtitle = optStr(raw.subtitle, "outline.subtitle");
  if (subtitle !== undefined) outline.subtitle = subtitle;
  return outline;
}

function substance(s: Slide): number {
  let n = 0;
  if (s.explanation && s.explanation.trim().length >= 20) n += 1;
  if (s.scenario && s.scenario.trim().length >= 30) n += 1;
  if (s.example && s.example.trim().length >= 20) n += 1;
  for (const p of s.points ?? []) if (p.text.trim().length >= 15) n += 1;
  for (const p of s.steps ?? []) if (p.text.trim().length >= 15) n += 1;
  n += (s.flow?.length ?? 0) + (s.mistakes?.length ?? 0) + (s.solutions?.length ?? 0);
  if (s.compare && s.compare.rows.length) n += s.compare.rows.length;
  if (s.code && s.code.content.trim()) n += 2;
  return n;
}

export function checkDeck(deck: DeckContent): string[] {
  const issues: string[] = [];
  const seenExp = new Map<string, number>();
  const seenPoints = new Map<string, number>();
  deck.slides.forEach((s, i) => {
    const tag = `第${i + 1}页《${s.title}》`;
    if (s.layout === "cover") {
      if (!s.tagline) issues.push(`${tag}：封面缺少 tagline 一句话核心介绍`);
      return;
    }
    if (substance(s) < 2) {
      issues.push(`${tag}：内容空洞，只有标题或要点过少，需补写解释/例子/解析等真实教学内容`);
    }
    if (!s.title.trim()) {
      issues.push(`第${i + 1}页：缺少页面标题 title，需补一个不超过 20 字的具体标题`);
    }
    if ((s.layout === "code" || s.layout === "result" || s.layout === "case") && s.code) {
      if (!s.code.output) issues.push(`${tag}：代码缺少运行结果 output`);
    }
    if (s.layout === "code" && (s.steps?.length ?? 0) < 3) {
      issues.push(`${tag}：缺少逐行解析 steps（至少3条）`);
    }
    if (s.layout === "concept" && !s.example) {
      issues.push(`${tag}：概念页缺少具体例子 example`);
    }
    if (s.layout === "answer" && (s.solutions?.length ?? 0) < 1) {
      issues.push(`${tag}：答案解析页缺少 solutions`);
    }
    if (s.layout === "compare" && !(s.compare && s.compare.rows.length)) {
      issues.push(`${tag}：对比页缺少 compare.rows 对照表内容`);
    }
    if (s.layout === "flow" && !(s.flow?.length)) {
      issues.push(`${tag}：流程页缺少 flow 步骤`);
    }
    if (s.layout === "mistakes" && !(s.mistakes?.length)) {
      issues.push(`${tag}：常见错误页缺少 mistakes 内容`);
    }
    if (s.layout === "bullets" && !(s.points?.length)) {
      issues.push(`${tag}：要点页缺少 points 内容`);
    }

    for (const [field, limit] of Object.entries(TEXT_LIMITS)) {
      const value = (s as unknown as Record<string, unknown>)[field];
      if (typeof value === "string" && value.endsWith(TRUNCATED)) {
        issues.push(`${tag}：${field} 超过 ${limit} 字被截断，请改写为不超过 ${limit} 字的完整内容`);
      }
    }

    const cap = POINT_CAPS[s.layout] ?? 5;
    if (cap && (s.points?.length ?? 0) > cap) {
      issues.push(`${tag}：要点 ${s.points?.length} 条，超过该版式可显示的 ${cap} 条，请合并精简`);
    }
    const lineCap = CODE_LINE_CAPS[s.layout];
    if (s.code && lineCap) {
      const lines = s.code.content.split("\n").length;
      if (lines > lineCap) {
        issues.push(`${tag}：代码 ${lines} 行，超过该版式可显示的 ${lineCap} 行，请精简`);
      }
    }

    const exp = (s.explanation ?? "").trim();
    if (exp) {
      const prev = seenExp.get(exp);
      if (prev !== undefined) issues.push(`${tag}：explanation 与第${prev + 1}页重复`);
      else seenExp.set(exp, i);
    }
    const pts = (s.points ?? []).map((p) => p.text.trim()).join("|");
    if (pts && (s.points?.length ?? 0) >= 2) {
      const prev = seenPoints.get(pts);
      if (prev !== undefined) issues.push(`${tag}：要点与第${prev + 1}页完全重复`);
      else seenPoints.set(pts, i);
    }
  });

  const layouts = deck.slides.map((s) => s.layout);
  if (!layouts.includes("exercise")) issues.push("整份课件缺少课堂练习页（exercise）");
  if (!layouts.includes("answer")) issues.push("整份课件缺少答案解析页（answer）");
  layouts.forEach((ly, i) => {
    if (ly === "exercise" && (i + 1 >= layouts.length || layouts[i + 1] !== "answer")) {
      issues.push(`第${i + 1}页练习后未紧跟答案解析页`);
    }
    if (ly === "exercise" && i + 1 < layouts.length && layouts[i + 1] === "answer") {
      const nq = deck.slides[i].points?.length ?? 0;
      const na = deck.slides[i + 1].solutions?.length ?? 0;
      if (nq && na && nq !== na) {
        issues.push(`第${i + 1}页练习 ${nq} 题，但第${i + 2}页答案只有 ${na} 题，需逐题对应`);
      }
    }
  });
  if (layouts[layouts.length - 1] !== "summary") issues.push("最后一页不是课程总结（summary）");
  if (!layouts.some((ly) => ly === "code" || ly === "case" || ly === "concept")) {
    issues.push("整份课件缺少概念讲解或实例演示页");
  }
  return issues;
}

function slideDumpValue(s: Slide): Record<string, unknown> {
  return {
    layout: s.layout,
    title: s.title,
    subtitle: s.subtitle ?? null,
    points: (s.points ?? []).map((p) => ({ text: p.text, highlight: p.highlight ?? false })),
    code: s.code
      ? { language: s.code.language, content: s.code.content, output: s.code.output ?? null }
      : null,
    explanation: s.explanation ?? null,
    note: s.note ?? null,
    theme: s.theme ?? null,
    en_title: s.en_title ?? null,
    category: s.category ?? null,
    level: s.level ?? null,
    tagline: s.tagline ?? null,
    scenario: s.scenario ?? null,
    example: s.example ?? null,
    steps: (s.steps ?? []).map((p) => ({ text: p.text, highlight: p.highlight ?? false })),
    flow: (s.flow ?? []).map((f) => ({ label: f.label, desc: f.desc })),
    compare: s.compare
      ? {
          a_name: s.compare.a_name,
          b_name: s.compare.b_name,
          rows: s.compare.rows.map((r) => ({ aspect: r.aspect, a: r.a, b: r.b })),
        }
      : null,
    mistakes: (s.mistakes ?? []).map((m) => ({ wrong: m.wrong, fix: m.fix, why: m.why })),
    solutions: (s.solutions ?? []).map((x) => ({ q: x.q, a: x.a, why: x.why })),
  };
}

export function mergeOutlineTitles(deck: DeckContent, outline: Outline): DeckContent {
  if (deck.slides.length !== outline.slides.length) return deck;
  deck.slides.forEach((slide, i) => {
    const plan = outline.slides[i];
    if (!slide.title.trim() && plan.title.trim()) slide.title = plan.title.trim().slice(0, 60);
  });
  return deck;
}

/** 把每页条目裁剪到版式可显示上限，保证预览、PPTX、讲解目标三处一致。 */
export function trimDeck(deck: DeckContent): DeckContent {
  for (const s of deck.slides) {
    const cap = POINT_CAPS[s.layout] ?? 5;
    if (cap && s.points) s.points = s.points.slice(0, cap);
    const stepCap = STEP_CAPS[s.layout];
    if (stepCap && s.steps) s.steps = s.steps.slice(0, stepCap);
    if (s.flow) s.flow = s.flow.slice(0, FLOW_CAP);
    if (s.compare) s.compare.rows = s.compare.rows.slice(0, ROW_CAP);
    if (s.mistakes) s.mistakes = s.mistakes.slice(0, MISTAKE_CAP);
    if (s.solutions) s.solutions = s.solutions.slice(0, SOLUTION_CAP);
    const lineCap = CODE_LINE_CAPS[s.layout];
    if (s.code && lineCap) s.code.content = clipLines(s.code.content, lineCap, CODE_MAX_LINE_CHARS);
  }
  return deck;
}

export async function qualityControl(deck: DeckContent, chat: ChatJson): Promise<DeckContent> {
  const issues = checkDeck(deck);
  if (issues.length === 0) return trimDeck(deck);
  const deckJson = JSON.stringify({
    title: deck.title,
    subtitle: deck.subtitle ?? null,
    audience: deck.audience,
    slides: deck.slides.map(slideDumpValue),
  });
  const user =
    "质检问题列表：\n" + issues.map((x) => `- ${x}`).join("\n") +
    "\n\n待修复课件 JSON：\n" + deckJson;
  let fixed: DeckContent;
  try {
    const raw = await chat(REPAIR_SYSTEM, user);
    fixed = normalizeDeck(raw);
  } catch {
    return trimDeck(deck);
  }
  // 修复结果必须保留原有页数，且问题数不能变多，否则宁可保留原稿
  if (!fixed.slides.length || fixed.slides[0].layout !== "cover") return trimDeck(deck);
  if (fixed.slides.length < deck.slides.length) return trimDeck(deck);
  if (checkDeck(fixed).length >= issues.length) return trimDeck(deck);
  return trimDeck(fixed);
}