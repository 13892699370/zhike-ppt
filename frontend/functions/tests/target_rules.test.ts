/** 云端 allowedTargets 与真实 SlideView SSR DOM 的规则一致性测试。
 *
 * 用例与 DOM 真值由 backend/scripts/export_lecture_target_cases.py 只读导出：
 * 281 例人工矩阵、52 例人工契约、137 页历史课件、400 例随机边界，
 * 每一例的 dom 都来自真实 frontend/components/SlideView.tsx 的 SSR 结果。
 */

import { allowedTargets } from "../lecture.ts";
import type { Slide } from "../types.ts";
import {
  assert,
  assertArrayEqual,
  assertSameSet,
  caseByName,
  casesOf,
  fixture,
  record,
  runnerInfo,
  suite,
  test,
  type FixtureCase,
} from "./harness.ts";

const GROUPS = ["matrix", "contract", "history", "random"] as const;

interface GroupStat {
  cases: number;
  overRefs: number;
  overCases: number;
  underRefs: number;
  underCases: number;
  duplicateRefs: number;
  nonExistentRefs: number;
  orderMismatch: number;
  domDuplicateRefs: number;
  pythonSkipped: number;
  pythonSetMismatch: number;
  pythonOrderMismatch: number;
  failures: string[];
}

function refsOf(item: FixtureCase): string[] {
  return allowedTargets(item.slide as unknown as Slide);
}

function sameArray(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((v, i) => v === b[i]);
}

function evaluate(group: string): GroupStat {
  const stat: GroupStat = {
    cases: 0,
    overRefs: 0,
    overCases: 0,
    underRefs: 0,
    underCases: 0,
    duplicateRefs: 0,
    nonExistentRefs: 0,
    orderMismatch: 0,
    domDuplicateRefs: 0,
    pythonSkipped: 0,
    pythonSetMismatch: 0,
    pythonOrderMismatch: 0,
    failures: [],
  };

  for (const item of casesOf(group)) {
    stat.cases += 1;
    const refs = refsOf(item);
    const dom = item.dom;
    const domSet = new Set(dom);
    const refSet = new Set(refs);

    const over = refs.filter((r) => !domSet.has(r));
    const under = dom.filter((r) => !refSet.has(r));
    const duplicates = refs.length - refSet.size;

    stat.overRefs += over.length;
    stat.nonExistentRefs += over.length;
    if (over.length) stat.overCases += 1;
    stat.underRefs += under.length;
    if (under.length) stat.underCases += 1;
    stat.duplicateRefs += duplicates;
    stat.domDuplicateRefs += item.domDuplicates;
    if (!sameArray(refs, dom)) stat.orderMismatch += 1;

    if (over.length || under.length || duplicates || !sameArray(refs, dom)) {
      stat.failures.push(
        `${item.name}：多报 [${over.join(", ")}]，少报 [${under.join(", ")}]，重复 ${duplicates}，` +
          `云端 [${refs.join(", ")}]，DOM [${dom.join(", ")}]`,
      );
    }

    if (item.pythonTargets === null) {
      stat.pythonSkipped += 1;
    } else {
      const py = item.pythonTargets;
      const pySet = new Set(py);
      const pyOver = refs.filter((r) => !pySet.has(r));
      const pyUnder = py.filter((r) => !refSet.has(r));
      if (pyOver.length || pyUnder.length) {
        stat.pythonSetMismatch += 1;
        stat.failures.push(
          `${item.name}：与 Python 不一致，云端 [${refs.join(", ")}]，Python [${py.join(", ")}]`,
        );
      }
      if (!sameArray(refs, py)) stat.pythonOrderMismatch += 1;
    }
  }
  return stat;
}

const stats: Record<string, GroupStat> = {};

suite("云端 target 规则", () => {
  test("fixture 与当前 SlideView.tsx 一致，且 DOM 已用真实 SSR 复核", () => {
    const info = runnerInfo();
    assert(
      info.slideviewSha256 === fixture().meta.slideview_sha256,
      `fixture 的 SlideView sha256=${fixture().meta.slideview_sha256} 与当前文件 ${info.slideviewSha256} 不一致，请重新导出 fixture`,
    );
    assert(info.domVerified, "fixture 的 DOM 未经真实 SSR 复核");
    assert(info.domMismatches.length === 0, `DOM 复核不一致：${info.domMismatches.slice(0, 5).join("；")}`);
    record("rules.domVerify", { cases: info.domCases, mismatches: info.domMismatches.length });
  });

  for (const group of GROUPS) {
    test(`${group}：与真实 DOM 0 多报、0 少报、0 重复、顺序一致`, () => {
      const stat = evaluate(group);
      stats[group] = stat;
      record(`rules.${group}`, stat);
      assert(stat.cases > 0, `${group} 没有任何用例`);
      assert(stat.failures.length === 0, `${group} 有 ${stat.failures.length} 例不一致：${stat.failures.slice(0, 5).join("；")}`);
    });
  }

  test("52 例人工契约：云端结果与人工写死的 expected 完全一致", () => {
    const failures: string[] = [];
    for (const item of casesOf("contract")) {
      const refs = refsOf(item);
      const expected = item.expected ?? [];
      const refSet = new Set(refs);
      const expSet = new Set(expected);
      const over = refs.filter((r) => !expSet.has(r));
      const under = expected.filter((r) => !refSet.has(r));
      if (over.length || under.length) {
        failures.push(`${item.name}：多报 [${over.join(", ")}]，少报 [${under.join(", ")}]`);
      }
    }
    record("rules.contractExpected", {
      cases: casesOf("contract").length,
      failed: failures.length,
      failures: failures.slice(0, 10),
    });
    assert(failures.length === 0, `契约用例失败 ${failures.length} 例：${failures.slice(0, 5).join("；")}`);
  });

  test("全部 870 例：云端与本地 Python allowed_targets 集合一致", () => {
    let compared = 0;
    let skipped = 0;
    const failures: string[] = [];
    for (const item of fixture().cases) {
      if (item.pythonTargets === null) {
        skipped += 1;
        continue;
      }
      compared += 1;
      const refs = refsOf(item);
      const pySet = new Set(item.pythonTargets);
      const refSet = new Set(refs);
      const over = refs.filter((r) => !pySet.has(r));
      const under = item.pythonTargets.filter((r) => !refSet.has(r));
      if (over.length || under.length) {
        failures.push(`${item.name}：云端 [${refs.join(", ")}]，Python [${item.pythonTargets.join(", ")}]`);
      }
    }
    record("rules.pythonParity", {
      compared,
      skipped,
      setMismatch: failures.length,
      orderMismatch: GROUPS.reduce((sum, g) => sum + (stats[g]?.pythonOrderMismatch ?? 0), 0),
      failures: failures.slice(0, 10),
    });
    assert(failures.length === 0, `与 Python 不一致 ${failures.length} 例：${failures.slice(0, 5).join("；")}`);
  });

  test("全部 870 例：云端与本地 Python allowed_targets 顺序一致", () => {
    const failures: string[] = [];
    let compared = 0;
    for (const item of fixture().cases) {
      if (item.pythonTargets === null) continue;
      compared += 1;
      const refs = refsOf(item);
      if (!sameArray(refs, item.pythonTargets)) {
        failures.push(`${item.name}：云端 [${refs.join(", ")}]，Python [${item.pythonTargets.join(", ")}]`);
      }
    }
    record("rules.pythonOrder", { compared, orderMismatch: failures.length, failures: failures.slice(0, 10) });
    assert(failures.length === 0, `顺序不一致 ${failures.length} 例：${failures.slice(0, 5).join("；")}`);
  });

  test("allowedTargets 是纯函数：不修改传入的 slide", () => {
    const failures: string[] = [];
    for (const item of fixture().cases) {
      const before = JSON.stringify(item.slide);
      refsOf(item);
      if (JSON.stringify(item.slide) !== before) failures.push(item.name);
    }
    record("rules.purity", { cases: fixture().cases.length, mutated: failures.length });
    assert(failures.length === 0, `以下用例的 slide 被修改：${failures.slice(0, 5).join(", ")}`);
  });

  test("覆盖全部 14 个版式", () => {
    const layouts = new Set(fixture().cases.map((c) => String(c.slide.layout)));
    const required = [
      "cover", "intro", "objectives", "concept", "code", "result", "case",
      "compare", "flow", "mistakes", "answer", "summary", "exercise", "bullets",
    ];
    const missing = required.filter((l) => !layouts.has(l));
    record("rules.layouts", { covered: [...layouts].sort(), missing });
    assert(missing.length === 0, `缺少版式：${missing.join(", ")}`);
  });

  test("关键边界：封面 title 恒存在、tagline 与 subtitle 二选一", () => {
    const both = caseByName("req03_cover_both");
    assertArrayEqual(refsOf(both), ["title", "tagline"], "封面同时存在 tagline 与 subtitle");
    assertArrayEqual(refsOf(both), both.dom, "封面 DOM 顺序");

    const onlySubtitle = caseByName("req02_cover_only_subtitle");
    assertArrayEqual(refsOf(onlySubtitle), ["title", "subtitle"], "封面只有 subtitle");

    const emptyTitle = caseByName("req04b_cover_title_and_deck_title_both_empty");
    assertArrayEqual(refsOf(emptyTitle), ["title"], "封面标题与 deckTitle 都为空时仍渲染 title");
  });

  test("关键边界：正文空标题不给 title，空页面返回空数组", () => {
    const noTitle = caseByName("extra_body_without_title");
    assertArrayEqual(refsOf(noTitle), ["point-0"], "正文空标题");

    const bare = caseByName("bullets::bare_no_title");
    const refs = refsOf(bare);
    assert(refs.length === 0, `空页面应返回空数组，实际 [${refs.join(", ")}]`);
    assert(bare.dom.length === 0, "空页面 DOM 应为空");
  });

  test("关键边界：code 版式按 steps 切换前缀，上限 6，且不出现 note", () => {
    const withSteps = caseByName("req10_code_layout_with_code");
    assertArrayEqual(refsOf(withSteps), ["title", "step-0", "step-1", "step-2", "code", "output"], "code 有 steps");

    const pointsOnly = caseByName("req13_code_points_without_steps");
    assertArrayEqual(refsOf(pointsOnly), ["title", "point-0", "point-1", "point-2", "point-3", "point-4", "point-5"], "code 无 steps");

    const overCap = caseByName("req13_code_steps_over_cap");
    assertArrayEqual(refsOf(overCap), ["title", "step-0", "step-1", "step-2", "step-3", "step-4", "step-5"], "code steps 超上限");

    for (const item of casesOf("matrix")) {
      if (item.slide.layout !== "code") continue;
      assert(!refsOf(item).includes("note"), `${item.name}：code 版式不得出现 note`);
    }
  });

  test("关键边界：summary / result 不给 note，case 的 scenario 与 example 二选一", () => {
    assertSameSet(refsOf(caseByName("req05_summary_with_note")), caseByName("req05_summary_with_note").dom, "summary 带 note");
    assert(!refsOf(caseByName("req05_summary_with_note")).includes("note"), "summary 不渲染 note");
    assert(!refsOf(caseByName("extra_result_note_not_rendered")).includes("note"), "result 不渲染 note");

    const withScenario = caseByName("req08_example_case_with_scenario_not_rendered");
    assertArrayEqual(refsOf(withScenario), ["title", "scenario"], "case 有 scenario 时不渲染 example");

    const withCode = caseByName("req08_example_case_with_code_not_rendered");
    assertArrayEqual(refsOf(withCode), ["title", "code", "output"], "case 有 code 时不渲染 example");
  });

  test("关键边界：结构化内容为空时回退到默认 points + note", () => {
    for (const name of [
      "req14_empty_compare_with_note",
      "req15_empty_flow_with_note",
      "req16_empty_mistakes_with_note",
      "req17_empty_answer_with_note",
    ]) {
      const item = caseByName(name);
      assertArrayEqual(refsOf(item), item.dom, `${name} 回退结果`);
      assert(refsOf(item).includes("note"), `${name} 回退后应包含 note`);
    }
  });

  test("汇总：多报 / 少报 / 重复 / 不存在 target 统计", () => {
    const total = GROUPS.reduce(
      (acc, g) => {
        const s = stats[g];
        if (!s) return acc;
        acc.cases += s.cases;
        acc.overRefs += s.overRefs;
        acc.underRefs += s.underRefs;
        acc.duplicateRefs += s.duplicateRefs;
        acc.nonExistentRefs += s.nonExistentRefs;
        acc.orderMismatch += s.orderMismatch;
        acc.domDuplicateRefs += s.domDuplicateRefs;
        return acc;
      },
      { cases: 0, overRefs: 0, underRefs: 0, duplicateRefs: 0, nonExistentRefs: 0, orderMismatch: 0, domDuplicateRefs: 0 },
    );
    record("rules.total", total);
    assert(total.overRefs === 0, `多报 ${total.overRefs} 个 target`);
    assert(total.underRefs === 0, `少报 ${total.underRefs} 个 target`);
    assert(total.duplicateRefs === 0, `重复 ${total.duplicateRefs} 个 target`);
    assert(total.nonExistentRefs === 0, `不存在 ${total.nonExistentRefs} 个 target`);
    assert(total.orderMismatch === 0, `顺序不一致 ${total.orderMismatch} 例`);
    assert(total.domDuplicateRefs === 0, `真实 DOM 出现重复 ref ${total.domDuplicateRefs} 个`);
  });
});
