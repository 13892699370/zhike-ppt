/** 讲稿路由的 mock 测试：只用内存假库，不连接数据库、不调用真实 LLM、不发起任何网络请求。 */

import { aiConfigured } from "../llm.ts";
import { application, type DbClient, type DbQuery } from "../routes.ts";
import type { StorageLike } from "../tts.ts";
import { assert, assertEqual, record, suite, test } from "./harness.ts";

const DECK_ID = "abc123";

interface FakeDbOptions {
  decks: Record<string, unknown>[];
  lectures: Record<string, unknown>[];
  failOn?: string;
}

interface FakeDb {
  client: DbClient;
  ops: string[];
  lectures: Record<string, unknown>[];
}

function createFakeDb(options: FakeDbOptions): FakeDb {
  const ops: string[] = [];
  const tables: Record<string, Record<string, unknown>[]> = {
    decks: options.decks.map((r) => ({ ...r })),
    lectures: options.lectures.map((r) => ({ ...r })),
  };

  const client = {
    from(table: string): DbQuery {
      const state = {
        mode: "select" as "select" | "insert" | "update" | "delete",
        filters: [] as [string, unknown][],
        payload: null as unknown,
      };
      const query = {
        select(): DbQuery {
          state.mode = "select";
          return query as unknown as DbQuery;
        },
        eq(column: string, value: unknown): DbQuery {
          state.filters.push([column, value]);
          return query as unknown as DbQuery;
        },
        order(): DbQuery {
          return query as unknown as DbQuery;
        },
        limit(): DbQuery {
          return query as unknown as DbQuery;
        },
        insert(rows: Record<string, unknown> | Record<string, unknown>[]): DbQuery {
          state.mode = "insert";
          state.payload = rows;
          return query as unknown as DbQuery;
        },
        update(values: Record<string, unknown>): DbQuery {
          state.mode = "update";
          state.payload = values;
          return query as unknown as DbQuery;
        },
        delete(): DbQuery {
          state.mode = "delete";
          return query as unknown as DbQuery;
        },
        then(
          onfulfilled?: (value: { data: Record<string, unknown>[] | null; error: { code?: string; message: string } | null }) => unknown,
          onrejected?: (reason: unknown) => unknown,
        ): unknown {
          ops.push(`${state.mode}:${table}`);
          if (options.failOn && options.failOn === table) {
            const failure = { data: null, error: { code: "db_down", message: "内部连接串 postgres://user:pass@host" } };
            return Promise.resolve(failure).then(onfulfilled, onrejected);
          }
          const rows = tables[table] ?? [];
          const matched = rows.filter((row) => state.filters.every(([c, v]) => row[c] === v));
          let data: Record<string, unknown>[] = matched;
          if (state.mode === "insert") {
            const inserted = Array.isArray(state.payload) ? state.payload : [state.payload];
            for (const row of inserted as Record<string, unknown>[]) rows.push({ ...row });
            data = inserted as Record<string, unknown>[];
          } else if (state.mode === "delete") {
            tables[table] = rows.filter((row) => !state.filters.every(([c, v]) => row[c] === v));
            data = matched;
          }
          return Promise.resolve({ data, error: null }).then(onfulfilled, onrejected);
        },
      };
      return query as unknown as DbQuery;
    },
  };

  return { client: client as unknown as DbClient, ops, lectures: tables.lectures };
}

const fakeStorage: StorageLike = {
  async download(): Promise<Response> {
    return new Response("", { status: 404 });
  },
  async upload(): Promise<unknown> {
    return {};
  },
  async remove(): Promise<unknown> {
    return {};
  },
};

const SLIDES = [
  { layout: "bullets", title: "第一页", points: [{ text: "要点" }] },
  { layout: "cover", title: "封面", tagline: "一句话" },
];

function deckRow(): Record<string, unknown> {
  return {
    id: DECK_ID,
    title: "测试课件",
    subtitle: null,
    audience: "零基础学生",
    prompt: "测试",
    slides_json: JSON.stringify(SLIDES),
    created_at: "2026-01-01T00:00:00.000Z",
  };
}

function lectureRequest(body: unknown, path = `/api/decks/${DECK_ID}/lecture`): Request {
  return new Request(`https://example.test/functions/v1/app${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function withNoNetwork<T>(fn: () => Promise<T>): Promise<T> {
  const original = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = (async () => {
    calls += 1;
    throw new Error("测试期间禁止发起网络请求");
  }) as typeof fetch;
  try {
    const value = await fn();
    assertEqual(calls, 0, "网络请求次数");
    return value;
  } finally {
    globalThis.fetch = original;
  }
}

suite("云端讲稿路由（mock 数据库）", () => {
  test("缓存命中：直接返回历史讲稿，不调用 LLM、不写数据库", async () => {
    const cached = [{ text: "历史讲稿。", target: "title" }];
    const db = createFakeDb({
      decks: [deckRow()],
      // 批次 0.3 起缓存带版本封装；旧数组缓存不再直接返回（见 lecture_cache.test.ts）
      lectures: [{
        deck_id: DECK_ID,
        slide_index: 0,
        segments_json: JSON.stringify({ version: 2, segments: cached }),
        created_at: "x"
      }],
    });
    const handle = application({ db: db.client, storage: fakeStorage });
    const res = await withNoNetwork(() => handle({ request: lectureRequest({ slide_index: 0 }) }));
    assertEqual(res.status, 200, "状态码");
    const body = (await res.json()) as { slide_index: number; segments: unknown[] };
    assertEqual(body.slide_index, 0, "页码");
    assertEqual(JSON.stringify(body.segments), JSON.stringify(cached), "返回缓存讲稿");
    assert(!db.ops.some((op) => op.startsWith("insert") || op.startsWith("delete")), `缓存命中不应写库：${db.ops.join(",")}`);
    record("routes.cacheHit", { ops: db.ops });
  });

  test("页码非法：返回 400 invalid_input", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const handle = application({ db: db.client, storage: fakeStorage });
    for (const index of [-1, 1.5, 31, "0", null]) {
      const res = await withNoNetwork(() => handle({ request: lectureRequest({ slide_index: index }) }));
      assertEqual(res.status, 400, `slide_index=${JSON.stringify(index)} 的状态码`);
      const body = (await res.json()) as { detail: { code: string } };
      assertEqual(body.detail.code, "invalid_input", "错误码");
    }
  });

  test("页码超出范围：返回 404 not_found", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const handle = application({ db: db.client, storage: fakeStorage });
    const res = await withNoNetwork(() => handle({ request: lectureRequest({ slide_index: 9 }) }));
    assertEqual(res.status, 404, "状态码");
    const body = (await res.json()) as { detail: { code: string } };
    assertEqual(body.detail.code, "not_found", "错误码");
  });

  test("课件 ID 非法：返回 404 not_found", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const handle = application({ db: db.client, storage: fakeStorage });
    const res = await withNoNetwork(() => handle({ request: lectureRequest({ slide_index: 0 }, "/api/decks/bad-id!/lecture") }));
    assertEqual(res.status, 404, "状态码");
  });

  test("缓存未命中且 AI 未配置：返回 503，不发起网络请求，不写数据库，不泄露堆栈", async () => {
    assertEqual(aiConfigured(), false, "测试环境必须没有配置 LLM_API_KEY");
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const handle = application({ db: db.client, storage: fakeStorage });
    const res = await withNoNetwork(() => handle({ request: lectureRequest({ slide_index: 0 }) }));
    assertEqual(res.status, 503, "状态码");
    const text = await res.text();
    const body = JSON.parse(text) as { detail: { code: string; message: string } };
    assertEqual(body.detail.code, "ai_not_configured", "错误码");
    assert(!text.includes("    at "), "响应不得包含异常堆栈");
    assert(!db.ops.some((op) => op.startsWith("insert") || op.startsWith("delete")), `生成失败不应写库：${db.ops.join(",")}`);
    record("routes.cacheMissNoAi", { ops: db.ops });
  });

  test("数据服务异常：返回 503 storage_error，且不泄露内部连接信息", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [], failOn: "decks" });
    const handle = application({ db: db.client, storage: fakeStorage });
    const res = await withNoNetwork(() => handle({ request: lectureRequest({ slide_index: 0 }) }));
    assertEqual(res.status, 503, "状态码");
    const text = await res.text();
    const body = JSON.parse(text) as { detail: { code: string; message: string } };
    assertEqual(body.detail.code, "storage_error", "错误码");
    assert(!text.includes("postgres://"), "响应不得包含内部连接信息");
    assert(!text.includes("    at "), "响应不得包含异常堆栈");
  });

  test("未知路径：返回 404 not_found", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const handle = application({ db: db.client, storage: fakeStorage });
    const res = await withNoNetwork(() => handle({ request: lectureRequest({ slide_index: 0 }, "/api/unknown") }));
    assertEqual(res.status, 404, "状态码");
  });
});
