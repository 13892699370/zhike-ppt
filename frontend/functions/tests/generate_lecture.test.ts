/** generateLecture() 的 mock chatJson 测试：14 个场景，不调用真实 LLM、不读 Secrets、不请求外部接口。 */

import { LLMError } from "../llm.ts";
import { allowedTargets, generateLecture } from "../lecture.ts";
import type { ChatJson, LectureSegment, Slide } from "../types.ts";
import {
  assert,
  assertArrayEqual,
  assertEqual,
  captureWarnings,
  caseByName,
  parseWarning,
  record,
  suite,
  test,
  type FixtureCase,
} from "./harness.ts";

const stats = {
  scenarios: 0,
  emptyRefsLlmCalls: 0,
  fillSegments: 0,
  fillIllegalTargets: 0,
  outputTargetsNotInDom: 0,
  droppedSegments: 0,
  droppedNonObject: 0,
  droppedEmptyText: 0,
  droppedNonStringText: 0,
  droppedNonStringTarget: 0,
  droppedInvalidTarget: 0,
  warningsWithLayout: 0,
  warningsTotal: 0,
};

function slideOf(item: FixtureCase): Slide {
  return item.slide as unknown as Slide;
}

function mockChat(payload: unknown): { chat: ChatJson; calls: { system: string; user: string }[] } {
  const calls: { system: string; user: string }[] = [];
  const chat: ChatJson = async (system, user) => {
    calls.push({ system, user });
    return payload as Record<string, unknown>;
  };
  return { chat, calls };
}

/** 覆盖该页全部 ref 的合法讲稿：用于排除自动补漏的干扰。 */
function coverAll(refs: readonly string[]): { text: string; target: string }[] {
  return refs.map((ref, i) => ({ text: `第 ${i + 1} 段：讲解 ${ref}。`, target: ref }));
}

interface RunResult {
  segments: LectureSegment[];
  warnings: Record<string, unknown>[];
  rawWarnings: string[];
  calls: { system: string; user: string }[];
}

async function run(slide: Slide, payload: unknown): Promise<RunResult> {
  const { chat, calls } = mockChat(payload);
  const captured = await captureWarnings(() =>
    generateLecture("测试课件", "零基础学生", slide, "", "", chat),
  );
  const warnings = captured.warnings.map(parseWarning);
  stats.warningsTotal += warnings.length;
  stats.warningsWithLayout += warnings.filter((w) => typeof w.layout === "string").length;
  for (const w of warnings) {
    stats.droppedSegments += typeof w.dropped === "number" ? w.dropped : 0;
    stats.droppedNonObject += typeof w.droppedNonObject === "number" ? w.droppedNonObject : 0;
    stats.droppedEmptyText += typeof w.droppedEmptyText === "number" ? w.droppedEmptyText : 0;
    stats.droppedNonStringText += typeof w.droppedNonStringText === "number" ? w.droppedNonStringText : 0;
    stats.droppedNonStringTarget += typeof w.droppedNonStringTarget === "number" ? w.droppedNonStringTarget : 0;
    stats.droppedInvalidTarget += typeof w.droppedInvalidTarget === "number" ? w.droppedInvalidTarget : 0;
  }
  return { segments: captured.value, warnings, rawWarnings: captured.warnings, calls };
}

function assertTargetsInDom(segments: LectureSegment[], dom: readonly string[], label: string): void {
  const domSet = new Set(dom);
  const bad = segments.filter((s) => !domSet.has(s.target));
  stats.outputTargetsNotInDom += bad.length;
  assert(bad.length === 0, `${label}：输出 target 不在真实 DOM 中：${bad.map((s) => s.target).join(", ")}`);
}

function droppedWarning(result: RunResult): Record<string, unknown> {
  const found = result.warnings.find((w) => w.event === "lecture_segments_dropped");
  if (!found) {
    throw new Error(`缺少 lecture_segments_dropped 告警，实际：${result.rawWarnings.join(" | ") || "（无）"}`);
  }
  return found;
}

suite("云端 generateLecture（mock chatJson）", () => {
  test("01 正常返回：合法 segment 原样保留，顺序不变，不产生告警", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const payload = { segments: coverAll(refs) };
    const result = await run(slide, payload);
    assertEqual(result.calls.length, 1, "chatJson 调用次数");
    assertEqual(result.warnings.length, 0, "告警数量");
    assertEqual(result.segments.length, refs.length, "段落数量");
    assertArrayEqual(result.segments.map((s) => s.target), refs, "target 顺序");
    assertArrayEqual(result.segments.map((s) => s.text), payload.segments.map((s) => s.text), "text 原样保留");
    assertTargetsInDom(result.segments, item.dom, "01");
  });

  test("02 非对象 segment：安全丢弃，不抛异常，其余段落保留", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const payload = {
      segments: [null, "纯字符串", 42, [], ...coverAll(refs)],
    };
    const result = await run(slide, payload);
    assertEqual(result.segments.length, refs.length, "保留段落数量");
    assertArrayEqual(result.segments.map((s) => s.target), refs, "保留段落 target");
    const warn = droppedWarning(result);
    assertEqual(warn.layout, "code", "告警包含 layout");
    assertEqual(warn.dropped, 4, "丢弃数量");
    assertEqual(warn.droppedNonObject, 4, "非对象丢弃数量");
    assertTargetsInDom(result.segments, item.dom, "02");
  });

  test("03 空 text：丢弃该段，不影响其他段落", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const payload = {
      segments: [
        { text: "", target: "title" },
        { text: "   ", target: "title" },
        { target: "code" },
        ...coverAll(refs),
      ],
    };
    const result = await run(slide, payload);
    assertEqual(result.segments.length, refs.length, "保留段落数量");
    const warn = droppedWarning(result);
    assertEqual(warn.droppedEmptyText, 3, "空 text 丢弃数量");
    assertEqual(warn.dropped, 3, "丢弃总数");
    assertTargetsInDom(result.segments, item.dom, "03");
  });

  test("04 非法 target：丢弃该段，绝不改写成其他 target", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const payload = {
      segments: [
        { text: "这一段指向不存在的元素。", target: "point-99" },
        ...coverAll(refs),
        { text: "这一段指向封面副标题。", target: "subtitle" },
      ],
    };
    const result = await run(slide, payload);
    assertEqual(result.segments.length, refs.length, "保留段落数量");
    assertArrayEqual(result.segments.map((s) => s.target), refs, "保留段落 target 未被改写");
    const warn = droppedWarning(result);
    assertEqual(warn.layout, "code", "告警包含 layout");
    assertEqual(warn.dropped, 2, "丢弃数量");
    const invalid = warn.invalidTargets as string[];
    assert(
      Array.isArray(invalid) && invalid.includes("point-99") && invalid.includes("subtitle"),
      `告警包含非法 target，实际 ${JSON.stringify(invalid)}`,
    );
    assertTargetsInDom(result.segments, item.dom, "04");
  });

  test("05 非字符串 target：安全丢弃并记录类型，不打印原始值", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const payload = {
      segments: [
        { text: "数字 target。", target: 42 },
        { text: "null target。", target: null },
        { text: "对象 target。", target: { secretRef: "title" } },
        { text: "布尔 target。", target: true },
        ...coverAll(refs),
      ],
    };
    const result = await run(slide, payload);
    assertEqual(result.segments.length, refs.length, "保留段落数量");
    const warn = droppedWarning(result);
    assertEqual(warn.droppedNonStringTarget, 4, "非字符串 target 丢弃数量");
    const invalid = warn.invalidTargets as string[];
    assert(
      Array.isArray(invalid) && invalid.length === 4 && invalid.every((v) => v.startsWith("<non-string:")),
      `非字符串 target 以类型描述记录，实际 ${JSON.stringify(invalid)}`,
    );
    assert(!result.rawWarnings.join("").includes("secretRef"), "告警不得打印对象 target 的原始内容");
    assertTargetsInDom(result.segments, item.dom, "05");
  });

  test("06 超过长度限制的 text：截断到 200 字", async () => {
    stats.scenarios += 1;
    const item = caseByName("bullets::bare");
    const slide = slideOf(item);
    const long = "讲".repeat(500);
    const result = await run(slide, { segments: [{ text: long, target: "title" }] });
    assertEqual(result.segments.length, 1, "段落数量");
    assertEqual(result.segments[0].text.length, 200, "截断后长度");
    assertEqual(result.segments[0].text, long.slice(0, 200), "截断内容");
    assertTargetsInDom(result.segments, item.dom, "06");
  });

  test("07 超过段数限制的 segments：最多输出 16 段", async () => {
    stats.scenarios += 1;
    const item = caseByName("bullets::bare");
    const slide = slideOf(item);
    const payload = {
      segments: Array.from({ length: 20 }, (_, i) => ({ text: `第 ${i + 1} 段讲稿。`, target: "title" })),
    };
    const result = await run(slide, payload);
    assertEqual(result.segments.length, 16, "输出段落数量");
    assertEqual(result.segments[0].text, "第 1 段讲稿。", "首段");
    assertEqual(result.segments[15].text, "第 16 段讲稿。", "末段");
    assertTargetsInDom(result.segments, item.dom, "07");
  });

  test("08 所有 segment 都无效：退回 refs[0] 的兜底段并补齐其余 ref，target 必须在 DOM 中", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const payload = {
      segments: [
        { text: "", target: "title" },
        { text: "非法 target。", target: "ghost" },
        null,
      ],
    };
    const result = await run(slide, payload);
    assertEqual(result.segments[0].target, refs[0], "兜底 target");
    assert(result.segments[0].text.length > 0, "兜底 text 不为空");
    assertEqual(result.segments.length, refs.length, "兜底 + 补漏后段落数量");
    for (const ref of refs) {
      assert(result.segments.some((s) => s.target === ref), `ref 未被覆盖：${ref}`);
    }
    assertTargetsInDom(result.segments, item.dom, "08");
  });

  test("09 allowedTargets 为空：不调用 LLM、不生成 title 段、不补漏、返回空数组并告警", async () => {
    stats.scenarios += 1;
    const item = caseByName("bullets::bare_no_title");
    const slide = slideOf(item);
    assertEqual(allowedTargets(slide).length, 0, "该页 refs 应为空");
    assertEqual(item.dom.length, 0, "该页 DOM 应为空");
    const result = await run(slide, { segments: [{ text: "不该被使用。", target: "title" }] });
    stats.emptyRefsLlmCalls += result.calls.length;
    assertEqual(result.calls.length, 0, "空 refs 的 LLM 调用次数");
    assertEqual(result.segments.length, 0, "输出段落数量");
    assert(result.warnings.some((w) => w.event === "lecture_empty_targets"), "缺少空 refs 告警");
    assert(result.warnings.every((w) => typeof w.layout === "string"), "告警包含 layout");
    assert(!result.segments.some((s) => s.target === "title"), "不得生成默认 title 段");
  });

  test("10 自动补漏：只补真实存在的 target，插在结尾小结之前，title 不补漏", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const modelSegments = [
      { text: "开场。", target: "title" },
      { text: "讲代码。", target: "code" },
      { text: "小结。", target: "title" },
    ];
    const result = await run(slide, { segments: modelSegments });
    const modelTargets = new Set(modelSegments.map((s) => s.target));
    const filled = result.segments.filter((s) => !modelTargets.has(s.target));
    stats.fillSegments += filled.length;
    const domSet = new Set(item.dom);
    const illegal = filled.filter((s) => !domSet.has(s.target));
    stats.fillIllegalTargets += illegal.length;

    assert(illegal.length === 0, `补漏产生非法 target：${illegal.map((s) => s.target).join(", ")}`);
    assert(!filled.some((s) => s.target === "title"), "title 不参与补漏");
    for (const ref of refs) {
      if (ref === "title") continue;
      assert(result.segments.some((s) => s.target === ref), `漏讲 ref 未被补齐：${ref}`);
    }
    const last = result.segments[result.segments.length - 1];
    assertEqual(last.text, "小结。", "结尾小结仍在最后");
    assertEqual(result.segments.length, modelSegments.length + filled.length, "段落总数");
    assertTargetsInDom(result.segments, item.dom, "10");
  });

  test("11 缺少可选字段：只有 layout 与 title 时规则与生成都正常", async () => {
    stats.scenarios += 1;
    const slide = { layout: "bullets", title: "只有标题" } as unknown as Slide;
    assertArrayEqual(allowedTargets(slide), ["title"], "缺省字段时的 refs");
    const result = await run(slide, {
      segments: [
        { text: "开场。", target: "title" },
        { text: "小结。", target: "title" },
      ],
    });
    assertEqual(result.segments.length, 2, "段落数量");
    assertArrayEqual(result.segments.map((s) => s.target), ["title", "title"], "target");
    assertTargetsInDom(result.segments, caseByName("bullets::bare").dom, "11");
  });

  test("12 异常 JSON：segments 缺失 / 非数组 / 整体非对象都不抛异常", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const payloads: unknown[] = [
      {},
      { segments: null },
      { segments: "不是数组" },
      { segments: { 0: { text: "x", target: "title" } } },
      null,
    ];
    for (const payload of payloads) {
      const label = `payload=${JSON.stringify(payload) ?? "null"}`;
      const result = await run(slide, payload);
      assertEqual(result.segments.length, refs.length, `${label} 时的段落数量`);
      assertEqual(result.segments[0].target, refs[0], `${label} 时的兜底 target`);
      assert(result.segments[0].text.length > 0, `${label} 兜底 text 不为空`);
      assertTargetsInDom(result.segments, item.dom, `12 ${label}`);
    }
  });

  test("13 LLM 超时：错误原样抛出，不吞异常、不产生讲稿", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const timeout = new LLMError("llm_timeout", "AI 请求超时，请稍后重试。");
    let caught: unknown = null;
    const captured = await captureWarnings(async () => {
      try {
        await generateLecture("测试课件", "零基础学生", slide, "", "", async () => {
          throw timeout;
        });
      } catch (e) {
        caught = e;
      }
    });
    assert(caught === timeout, "超时的错误实例必须原样抛出");
    assertEqual((caught as LLMError).code, "llm_timeout", "错误码");
    assertEqual(captured.warnings.length, 0, "超时不应产生讲稿告警");
  });

  test("14 LLM 错误：LLMError 与普通 Error 都原样抛出，不包装成不透明错误", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const llmError = new LLMError("llm_error", "AI 服务返回错误（HTTP 500）。");
    const plain = new Error("底层网络异常");

    for (const expected of [llmError, plain]) {
      let caught: unknown = null;
      try {
        await generateLecture("测试课件", "零基础学生", slide, "", "", async () => {
          throw expected;
        });
      } catch (e) {
        caught = e;
      }
      assert(caught === expected, `错误实例必须原样抛出：${expected.message}`);
    }
  });

  test("提示词中的可用 target 与 allowedTargets 完全一致", async () => {
    stats.scenarios += 1;
    const item = caseByName("compare::full");
    const slide = slideOf(item);
    const refs = allowedTargets(slide);
    const result = await run(slide, { segments: [{ text: "开场。", target: "title" }] });
    assertEqual(result.calls.length, 1, "chatJson 调用次数");
    const expected = `该页可用 target：[${refs.map((r) => JSON.stringify(r)).join(", ")}]`;
    assert(result.calls[0].user.includes(expected), `提示词缺少准确的 target 列表：${expected}`);
    assertTargetsInDom(result.segments, item.dom, "提示词");
  });

  test("告警不泄露完整课件内容", async () => {
    stats.scenarios += 1;
    const item = caseByName("code::full");
    const slide = slideOf(item);
    const result = await run(slide, { segments: [{ text: "非法。", target: "ghost" }] });
    const raw = result.rawWarnings.join("");
    const explanation = String(slide.explanation ?? "");
    const note = String(slide.note ?? "");
    assert(explanation.length > 0 && !raw.includes(explanation), "告警不得包含完整 explanation");
    assert(note.length > 0 && !raw.includes(note), "告警不得包含完整 note");
    assert(!raw.includes("Bearer"), "告警不得包含凭证");
    assertTargetsInDom(result.segments, item.dom, "告警");
  });

  test("汇总：mock 场景指标", () => {
    record("mock", { ...stats });
    assert(stats.emptyRefsLlmCalls === 0, `空 refs 触发 ${stats.emptyRefsLlmCalls} 次 LLM 调用`);
    assert(stats.fillIllegalTargets === 0, `补漏产生 ${stats.fillIllegalTargets} 个非法 target`);
    assert(stats.outputTargetsNotInDom === 0, `输出 ${stats.outputTargetsNotInDom} 个 DOM 中不存在的 target`);
  });
});
