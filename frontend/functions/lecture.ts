import type { ChatJson, LectureSegment, Slide } from "./types.ts";

export const LECTURE_SYSTEM = `你是一名亲切、专业的中小学/入门课程教师，正在课堂上逐页讲解 PPT。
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
8. target 必须是该页真实存在的元素 ref，segments 顺序即讲课顺序。`;

export const MAX_SEGMENTS = 16;
export const MAX_TEXT_LENGTH = 200;
const MAX_LOGGED_TARGETS = 16;
const MAX_LOGGED_TARGET_LENGTH = 64;

export function warn(event: string, fields: Record<string, unknown>): void {
  // 结构化告警：只记录版式、丢弃数量与 target，不记录课件正文与任何凭证。
  console.warn(JSON.stringify({ event, ...fields }));
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function describeNonString(value: unknown): string {
  if (value === null) return "<non-string: null>";
  if (Array.isArray(value)) return "<non-string: array>";
  return `<non-string: ${typeof value}>`;
}

function truncate(value: string): string {
  return value.length > MAX_LOGGED_TARGET_LENGTH
    ? `${value.slice(0, MAX_LOGGED_TARGET_LENGTH)}…`
    : value;
}

function pushIndexed(refs: string[], prefix: string, items: readonly unknown[], cap: number): void {
  const count = Math.min(items.length, cap);
  for (let i = 0; i < count; i += 1) refs.push(`${prefix}-${i}`);
}

/** SlideBody 末尾的默认要点渲染。
 *  bullets 版式直接走这里；compare / flow / mistakes / answer 在结构化内容为空时
 *  break 出 switch，同样落到这段默认渲染。 */
function fallbackBodyRefs(slide: Slide): string[] {
  const refs: string[] = [];
  pushIndexed(refs, "point", slide.points ?? [], 5);
  if (slide.note) refs.push("note");
  return refs;
}

/** 严格镜像 frontend/components/SlideView.tsx 实际渲染出的 data-lecture-ref。
 *
 *  多报一个 ref，讲稿就会指向页面上不存在的元素，高亮框凭空消失；
 *  少报一个 ref，合法讲稿会被误判为非法。这里只认 SlideView 的真实渲染条件，
 *  与 limits.ts 的生成上限无关。 */
export function allowedTargets(slide: Slide): string[] {
  if (slide.layout === "cover") {
    // Cover：title 无条件渲染（内容回退到 deckTitle）；tagline / subtitle 只渲染一个。
    const refs = ["title"];
    if (slide.tagline) refs.push("tagline");
    else if (slide.subtitle) refs.push("subtitle");
    return refs;
  }

  // SlideInner：非封面 title 仅在 slide.title 非空时渲染。
  const refs: string[] = slide.title ? ["title"] : [];
  const points = slide.points ?? [];
  const steps = slide.steps ?? [];

  switch (slide.layout) {
    case "intro":
      if (slide.scenario) refs.push("scenario");
      pushIndexed(refs, "point", points, 3);
      if (slide.note) refs.push("note");
      return refs;

    case "objectives":
      pushIndexed(refs, "point", points, 4);
      if (slide.note) refs.push("note");
      return refs;

    case "concept":
      if (slide.explanation) refs.push("explanation");
      if (slide.example) refs.push("example");
      pushIndexed(refs, "point", points, 4);
      if (slide.note) refs.push("note");
      return refs;

    case "code": {
      if (slide.explanation) refs.push("explanation");
      // items = steps.length ? steps : points；ref 前缀随 items 来源切换。
      const items = steps.length ? steps : points;
      pushIndexed(refs, steps.length ? "step" : "point", items, 6);
      if (slide.code) {
        refs.push("code");
        if (slide.code.output) refs.push("output");
      }
      return refs;
    }

    case "result":
      if (slide.code) {
        refs.push("code");
        if (slide.code.output) refs.push("output");
      }
      if (slide.explanation) refs.push("explanation");
      pushIndexed(refs, "point", points, 4);
      return refs;

    case "case":
      // scenario 存在时 example 不渲染；example 还要求本页没有代码。
      if (slide.scenario) refs.push("scenario");
      else if (slide.example && !slide.code) refs.push("example");
      if (slide.code) {
        refs.push("code");
        if (slide.code.output) refs.push("output");
      }
      pushIndexed(refs, "point", points, 4);
      if (slide.note) refs.push("note");
      return refs;

    case "compare": {
      const rows = slide.compare?.rows ?? [];
      if (!rows.length) break;
      pushIndexed(refs, "row", rows, 5);
      if (slide.note) refs.push("note");
      return refs;
    }

    case "flow": {
      const flow = slide.flow ?? [];
      if (!flow.length) break;
      if (slide.explanation) refs.push("explanation");
      pushIndexed(refs, "step", flow, 5);
      if (slide.note) refs.push("note");
      return refs;
    }

    case "mistakes": {
      const mistakes = slide.mistakes ?? [];
      if (!mistakes.length) break;
      pushIndexed(refs, "row", mistakes, 4);
      if (slide.note) refs.push("note");
      return refs;
    }

    case "answer": {
      const solutions = slide.solutions ?? [];
      if (!solutions.length) break;
      pushIndexed(refs, "row", solutions, 4);
      if (slide.note) refs.push("note");
      return refs;
    }

    case "summary":
      pushIndexed(refs, "point", points, 6);
      return refs;

    case "exercise":
      pushIndexed(refs, "point", points, 4);
      if (slide.note) refs.push("note");
      return refs;

    default:
      break;
  }

  // bullets 与未知版式：SlideBody 的默认要点渲染。
  return refs.concat(fallbackBodyRefs(slide));
}

function fallbackSegment(target: string, slide: Slide): string {
  if (target === "code") {
    return "我们一起来看这段代码，注意它的写法：每一部分都有各自的作用，运行后就会得到下面的结果。";
  }
  if (target === "output") {
    return "看一下运行结果，它和代码是一一对应的，大家可以对照着理解。";
  }
  if (target.startsWith("point-")) {
    const i = parseInt(target.split("-")[1], 10);
    const points = slide.points ?? [];
    if (i < points.length) {
      return `这里再强调一个重点：${points[i].text}。请大家记住这一点。`;
    }
  }
  if (target.startsWith("step-")) {
    const i = parseInt(target.split("-")[1], 10);
    const steps = slide.steps ?? [];
    if (i < steps.length) {
      return `我们逐步来看：${steps[i].text}`;
    }
    const flow = slide.flow ?? [];
    if (i < flow.length) {
      const st = flow[i];
      return `第${i + 1}步是${st.label}：${st.desc}`;
    }
  }
  if (target.startsWith("row-")) {
    const i = parseInt(target.split("-")[1], 10);
    if (slide.compare && i < slide.compare.rows.length) {
      const r = slide.compare.rows[i];
      return `从${r.aspect}这个维度对比：${slide.compare.a_name}是${r.a}，而${slide.compare.b_name}是${r.b}。`;
    }
    const mistakes = slide.mistakes ?? [];
    if (i < mistakes.length) {
      const m = mistakes[i];
      return `注意这个常见错误：${m.wrong}。正确写法是${m.fix}，因为${m.why}`;
    }
    const solutions = slide.solutions ?? [];
    if (i < solutions.length) {
      const sol = solutions[i];
      return `第${i + 1}题的答案是：${sol.a}。思路是${sol.why}`;
    }
  }
  if (target === "scenario") {
    return slide.scenario || "我们先从一个生活场景进入今天的学习。";
  }
  if (target === "example") {
    return `举一个具体的例子：${slide.example}`;
  }
  if (target === "explanation") {
    return slide.explanation || "我们先整体理解这一页的内容。";
  }
  if (target === "note") {
    return `最后提醒大家：${slide.note}`;
  }
  if (target === "tagline") {
    return slide.tagline || "";
  }
  if (target === "subtitle") {
    return slide.subtitle || "";
  }
  return `这一页的主题是${slide.title}，我们围绕它展开学习。`;
}

function slideDumpJson(slide: Slide): string {
  return JSON.stringify({
    layout: slide.layout,
    title: slide.title,
    subtitle: slide.subtitle ?? null,
    points: (slide.points ?? []).map((p) => ({ text: p.text, highlight: p.highlight ?? false })),
    code: slide.code
      ? { language: slide.code.language, content: slide.code.content, output: slide.code.output ?? null }
      : null,
    explanation: slide.explanation ?? null,
    note: slide.note ?? null,
    theme: slide.theme ?? null,
    en_title: slide.en_title ?? null,
    category: slide.category ?? null,
    level: slide.level ?? null,
    tagline: slide.tagline ?? null,
    scenario: slide.scenario ?? null,
    example: slide.example ?? null,
    steps: (slide.steps ?? []).map((p) => ({ text: p.text, highlight: p.highlight ?? false })),
    flow: (slide.flow ?? []).map((f) => ({ label: f.label, desc: f.desc })),
    compare: slide.compare
      ? {
          a_name: slide.compare.a_name,
          b_name: slide.compare.b_name,
          rows: slide.compare.rows.map((r) => ({ aspect: r.aspect, a: r.a, b: r.b })),
        }
      : null,
    mistakes: (slide.mistakes ?? []).map((m) => ({ wrong: m.wrong, fix: m.fix, why: m.why })),
    solutions: (slide.solutions ?? []).map((x) => ({ q: x.q, a: x.a, why: x.why })),
  });
}

export async function generateLecture(
  deckTitle: string,
  audience: string,
  slide: Slide,
  prevTitle: string,
  nextTitle: string,
  chat: ChatJson,
): Promise<LectureSegment[]> {
  const refs = allowedTargets(slide);
  if (!refs.length) {
    // 页面没有任何可高亮元素时，编造 target 只会让高亮框凭空消失：
    // 不调用 LLM、不生成默认 title 段、不补漏，如实返回空讲稿。
    warn("lecture_empty_targets", { layout: slide.layout });
    return [];
  }

  const user =
    `课程：${deckTitle}；教学对象：${audience}。\n` +
    `上一页标题：${prevTitle || "无（这是第一页）"}；下一页标题：${nextTitle || "无（这是最后一页）"}。\n` +
    `当前页内容 JSON：\n${slideDumpJson(slide)}\n` +
    `该页可用 target：[${refs.map((r) => JSON.stringify(r)).join(", ")}]`;
  const raw = await chat(LECTURE_SYSTEM, user);

  const rawSegments = isRecord(raw) ? raw["segments"] : undefined;
  if (rawSegments !== undefined && !Array.isArray(rawSegments)) {
    warn("lecture_segments_invalid", { layout: slide.layout, received: describeNonString(rawSegments) });
  }
  const segments = Array.isArray(rawSegments) ? rawSegments : [];
  const allowed = new Set(refs);
  const clean: LectureSegment[] = [];
  const invalidTargets: string[] = [];
  let droppedNonObject = 0;
  let droppedEmptyText = 0;
  let droppedNonStringText = 0;
  let droppedNonStringTarget = 0;
  let droppedInvalidTarget = 0;

  for (const seg of segments.slice(0, MAX_SEGMENTS)) {
    if (!isRecord(seg)) {
      droppedNonObject += 1;
      continue;
    }
    const rawText = seg["text"];
    if (typeof rawText !== "string") {
      if (rawText !== undefined) droppedNonStringText += 1;
      else droppedEmptyText += 1;
      continue;
    }
    const text = rawText.trim();
    if (!text) {
      droppedEmptyText += 1;
      continue;
    }
    const rawTarget = seg["target"];
    if (typeof rawTarget !== "string") {
      droppedNonStringTarget += 1;
      invalidTargets.push(describeNonString(rawTarget));
      continue;
    }
    const target = rawTarget.trim();
    // 无效 target 一律丢弃，不改写成别的元素：改写会让高亮指向与讲稿内容
    // 无关的元素，比少一段讲稿更容易误导学生。
    if (!allowed.has(target)) {
      droppedInvalidTarget += 1;
      invalidTargets.push(truncate(target));
      continue;
    }
    clean.push({ text: text.slice(0, MAX_TEXT_LENGTH), target });
  }

  const dropped =
    droppedNonObject + droppedEmptyText + droppedNonStringText + droppedNonStringTarget + droppedInvalidTarget;
  if (dropped > 0) {
    warn("lecture_segments_dropped", {
      layout: slide.layout,
      dropped,
      invalidTargets: invalidTargets.slice(0, MAX_LOGGED_TARGETS),
      droppedNonObject,
      droppedEmptyText,
      droppedNonStringText,
      droppedNonStringTarget,
      droppedInvalidTarget,
    });
  }

  if (!clean.length) {
    clean.push({ text: fallbackSegment(refs[0], slide), target: refs[0] });
  }

  const covered = new Set(clean.map((s) => s.target));
  const missing = refs.filter((ref) => !covered.has(ref) && ref !== "title");
  if (missing.length) {
    const extra = missing.map((ref) => ({ text: fallbackSegment(ref, slide), target: ref }));
    // 补漏段落插在结尾小结之前，保证讲课仍以小结收尾。
    if (clean.length > 1) {
      clean.splice(clean.length - 1, 0, ...extra);
    } else {
      clean.push(...extra);
    }
  }
  return clean.slice(0, MAX_SEGMENTS);
}
