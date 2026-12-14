/** 前端讲稿状态测试用的极简断言与用例注册。
 *  与云端 functions/tests/harness.ts 相互独立：前端没有引入任何测试框架，
 *  这里只用 Node 自带能力，保证测试可重复执行。 */

export interface TestResult {
  suite: string;
  name: string;
  ok: boolean;
  error?: string;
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

export const metrics: Record<string, unknown> = {};

export function record(key: string, value: unknown): void {
  metrics[key] = value;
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
        error: e instanceof Error ? e.message : String(e)
      });
    }
  }
  return {
    results,
    passed: results.filter((r) => r.ok).length,
    failed: results.filter((r) => !r.ok).length
  };
}
