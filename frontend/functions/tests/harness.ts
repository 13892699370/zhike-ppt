/** 极简测试框架：云端函数目录不引入任何测试依赖，直接用 Node + sucrase 运行。 */

export interface FixtureCase {
  name: string;
  group: string;
  slide: Record<string, unknown>;
  deckTitle: string;
  audience: string;
  index: number;
  total: number;
  expected: string[] | null;
  pythonTargets: string[] | null;
  dom: string[];
  domDuplicates: number;
}

export interface Fixture {
  meta: {
    slideview_sha256: string;
    seed: number;
    random_count: number;
    counts: Record<string, number>;
    total: number;
  };
  cases: FixtureCase[];
}

let currentFixture: Fixture | null = null;

export function setFixture(value: Fixture): void {
  currentFixture = value;
}

export function fixture(): Fixture {
  if (!currentFixture) throw new Error("fixture 未注入");
  return currentFixture;
}

export function casesOf(group: string): FixtureCase[] {
  return fixture().cases.filter((c) => c.group === group);
}

export function caseByName(name: string): FixtureCase {
  const found = fixture().cases.find((c) => c.name === name);
  if (!found) throw new Error(`fixture 中找不到用例：${name}`);
  return found;
}

export interface RunnerInfo {
  slideviewSha256: string;
  domVerified: boolean;
  domCases: number;
  domMismatches: string[];
}

let currentRunnerInfo: RunnerInfo | null = null;

export function setRunnerInfo(value: RunnerInfo): void {
  currentRunnerInfo = value;
}

export function runnerInfo(): RunnerInfo {
  if (!currentRunnerInfo) throw new Error("runnerInfo 未注入");
  return currentRunnerInfo;
}

type TestFn = () => void | Promise<void>;

interface Registered {
  suite: string;
  name: string;
  fn: TestFn;
}

const registered: Registered[] = [];
let currentSuite = "default";

export function suite(name: string, fn: () => void): void {
  const previous = currentSuite;
  currentSuite = name;
  try {
    fn();
  } finally {
    currentSuite = previous;
  }
}

export function test(name: string, fn: TestFn): void {
  registered.push({ suite: currentSuite, name, fn });
}

export function assert(condition: unknown, message: string): void {
  if (!condition) throw new Error(message);
}

export function assertEqual(actual: unknown, expected: unknown, message: string): void {
  if (actual !== expected) {
    throw new Error(`${message}｜期望 ${String(expected)}，实际 ${String(actual)}`);
  }
}

export function assertArrayEqual(actual: readonly string[], expected: readonly string[], message: string): void {
  if (actual.length !== expected.length || actual.some((v, i) => v !== expected[i])) {
    throw new Error(`${message}｜期望 [${expected.join(", ")}]，实际 [${actual.join(", ")}]`);
  }
}

export function assertSameSet(actual: readonly string[], expected: readonly string[], message: string): void {
  const a = new Set(actual);
  const b = new Set(expected);
  const over = [...a].filter((x) => !b.has(x));
  const under = [...b].filter((x) => !a.has(x));
  if (over.length || under.length) {
    throw new Error(`${message}｜多报 [${over.join(", ")}]，少报 [${under.join(", ")}]`);
  }
}

export const metrics: Record<string, unknown> = {};

export function record(key: string, value: unknown): void {
  metrics[key] = value;
}

export async function captureWarnings<T>(fn: () => T | Promise<T>): Promise<{ value: Awaited<T>; warnings: string[] }> {
  const warnings: string[] = [];
  const original = console.warn;
  console.warn = (...args: unknown[]) => {
    warnings.push(args.map((a) => (typeof a === "string" ? a : JSON.stringify(a))).join(" "));
  };
  try {
    const value = await fn();
    return { value, warnings };
  } finally {
    console.warn = original;
  }
}

export function parseWarning(raw: string): Record<string, unknown> {
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
  } catch {
    // 非 JSON 告警按原文保留，由调用方断言失败
  }
  return { __raw: raw };
}

export interface TestResult {
  suite: string;
  name: string;
  ok: boolean;
  error?: string;
}

export async function runAll(): Promise<{ results: TestResult[]; passed: number; failed: number }> {
  const results: TestResult[] = [];
  for (const item of registered) {
    try {
      await item.fn();
      results.push({ suite: item.suite, name: item.name, ok: true });
    } catch (e) {
      results.push({
        suite: item.suite,
        name: item.name,
        ok: false,
        error: e instanceof Error ? e.message : String(e),
      });
    }
  }
  return {
    results,
    passed: results.filter((r) => r.ok).length,
    failed: results.filter((r) => !r.ok).length,
  };
}
