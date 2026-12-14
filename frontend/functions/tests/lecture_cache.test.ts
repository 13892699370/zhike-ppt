/** 讲稿缓存版本兼容与异常保护测试。
 *
 *  A 组 16 项：缓存格式识别与结构校验（纯函数，不触库）。
 *  B 组 14 项 + 3 项补充：缓存生成、读取、写入与并发（内存假库 + 假 LLM）。
 *
 *  全程不连接任何数据库、不调用真实模型、不发起真实网络请求：
 *  LLM 通过替换 globalThis.fetch 与临时环境变量模拟，测试结束即还原。 */

import { LECTURE_CACHE_VERSION, readLectureCache, serializeLectureCache, type LectureCacheRead } from "../lectureCache.ts";
import { application, type DbClient, type DbQuery } from "../routes.ts";
import type { StorageLike } from "../tts.ts";
import type { LectureSegment, Slide } from "../types.ts";
import { assert, assertEqual, captureWarnings, parseWarning, record, suite, test } from "./harness.ts";

const DECK_ID = "cache01";

const SLIDE: Slide = {
  layout: "bullets",
  title: "第一页",
  points: [{ text: "要点一" }, { text: "要点二" }],
  note: "提示"
};
const SLIDE_NO_REFS: Slide = { layout: "bullets", title: "", points: [] };
const SLIDE_OTHER: Slide = { layout: "bullets", title: "第三页", points: [{ text: "要点A" }] };
const DECK_SLIDES: Slide[] = [SLIDE, SLIDE_NO_REFS, SLIDE_OTHER];

const LLM_SEGMENTS: LectureSegment[] = [
  { text: "先看标题。", target: "title" },
  { text: "再看要点一。", target: "point-0" },
  { text: "然后是要点二。", target: "point-1" },
  { text: "最后提示。", target: "note" }
];

const LEGACY_JSON = JSON.stringify([{ text: "旧版本讲稿。", target: "title" }]);
const CURRENT_JSON = serializeLectureCache(LLM_SEGMENTS);

function reasonOf(read: LectureCacheRead): string {
  if (read.kind === "hit") return "hit";
  return `${read.kind}:${read.reason}`;
}

function segmentsOf(read: LectureCacheRead): LectureSegment[] {
  if (read.kind !== "hit") throw new Error(`期望命中，实际 ${reasonOf(read)}`);
  return read.segments;
}

function wrap(segments: unknown): string {
  return JSON.stringify({ version: LECTURE_CACHE_VERSION, segments });
}

/* ------------------------------ 假库 ------------------------------ */

interface FakeFail {
  mode: "select" | "insert" | "update" | "delete";
  table: string;
  code?: string;
}

interface FakeDb {
  client: DbClient;
  ops: string[];
  tables: Record<string, Record<string, unknown>[]>;
}

function createFakeDb(options: {
  decks: Record<string, unknown>[];
  lectures: Record<string, unknown>[];
  fail?: FakeFail[];
}): FakeDb {
  const ops: string[] = [];
  const tables: Record<string, Record<string, unknown>[]> = {
    decks: options.decks.map((r) => ({ ...r })),
    lectures: options.lectures.map((r) => ({ ...r }))
  };

  const client = {
    from(table: string): DbQuery {
      const state = {
        mode: "select" as "select" | "insert" | "update" | "delete",
        filters: [] as [string, unknown][],
        payload: null as unknown,
        limit: 0
      };
      const query = {
        // 写在前的 select() 只表示「返回哪些列」，不能把 insert/update 改回查询
        select(): DbQuery {
          return query as unknown as DbQuery;
        },
        eq(column: string, value: unknown): DbQuery {
          state.filters.push([column, value]);
          return query as unknown as DbQuery;
        },
        order(): DbQuery {
          return query as unknown as DbQuery;
        },
        limit(n: number): DbQuery {
          state.limit = n;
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
          onfulfilled?: (value: { data: Record<string, unknown>[] | null; error: { code?: string; message?: string } | null }) => unknown,
          onrejected?: (reason: unknown) => unknown
        ): unknown {
          ops.push(`${state.mode}:${table}`);
          const failure = (options.fail ?? []).find((f) => f.mode === state.mode && f.table === table);
          if (failure) {
            const result = {
              data: null,
              error: { code: failure.code ?? "db_down", message: "内部连接串 postgres://user:pass@host" }
            };
            return Promise.resolve(result).then(onfulfilled, onrejected);
          }
          const all = tables[table] ?? [];
          const matched = all.filter((row) => state.filters.every(([c, v]) => row[c] === v));
          if (state.mode === "insert") {
            const inserted = (Array.isArray(state.payload) ? state.payload : [state.payload]) as Record<string, unknown>[];
            // 与本地库一致：(deck_id, slide_index) 唯一
            const clash =
              table === "lectures" &&
              inserted.some((row) => all.some((r) => r.deck_id === row.deck_id && r.slide_index === row.slide_index));
            if (clash) {
              const result = {
                data: null,
                error: { code: "duplicate_key", message: "duplicate key value violates unique constraint" }
              };
              return Promise.resolve(result).then(onfulfilled, onrejected);
            }
            for (const row of inserted) all.push({ ...row });
            return Promise.resolve({ data: inserted.map((r) => ({ ...r })), error: null }).then(onfulfilled, onrejected);
          }
          if (state.mode === "update") {
            const values = state.payload as Record<string, unknown>;
            for (const row of matched) Object.assign(row, values);
            return Promise.resolve({ data: matched.map((r) => ({ ...r })), error: null }).then(onfulfilled, onrejected);
          }
          if (state.mode === "delete") {
            tables[table] = all.filter((row) => !state.filters.every(([c, v]) => row[c] === v));
            return Promise.resolve({ data: matched, error: null }).then(onfulfilled, onrejected);
          }
          const data = state.limit > 0 ? matched.slice(0, state.limit) : matched;
          return Promise.resolve({ data, error: null }).then(onfulfilled, onrejected);
        }
      };
      return query as unknown as DbQuery;
    }
  };

  return { client: client as unknown as DbClient, ops, tables };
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
  }
};

/* ------------------------------ 假 LLM ------------------------------ */

interface LlmControl {
  calls: number;
  payload: unknown;
  status: number;
  gate: Promise<void> | null;
  restore: () => void;
}

function installLlm(payload: unknown): LlmControl {
  const control: LlmControl = { calls: 0, payload, status: 200, gate: null, restore: () => {} };
  const originalFetch = globalThis.fetch;
  const originalEnv: Record<string, string | undefined> = { ...process.env };
  process.env.LLM_API_KEY = "test-key";
  process.env.LLM_BASE_URL = "https://llm.invalid/v1";
  process.env.LLM_MODEL = "test-model";

  globalThis.fetch = (async () => {
    control.calls += 1;
    if (control.gate) await control.gate;
    if (control.status !== 200) return new Response("upstream failure", { status: control.status });
    return new Response(
      JSON.stringify({ choices: [{ message: { content: JSON.stringify(control.payload) } }] }),
      { status: 200, headers: { "content-type": "application/json" } }
    );
  }) as typeof fetch;

  control.restore = () => {
    globalThis.fetch = originalFetch;
    for (const name of ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"]) {
      const value = originalEnv[name];
      if (value === undefined) delete process.env[name];
      else process.env[name] = value;
    }
  };
  return control;
}

/* ------------------------------ 路由调用 ------------------------------ */

function deckRow(): Record<string, unknown> {
  return {
    id: DECK_ID,
    title: "缓存测试课件",
    subtitle: null,
    audience: "零基础学生",
    prompt: "测试",
    slides_json: JSON.stringify(DECK_SLIDES),
    created_at: "2026-01-01T00:00:00.000Z"
  };
}

function cacheRow(index: number, segmentsJson: string, createdAt = "2026-01-01T00:00:00.000Z"): Record<string, unknown> {
  return { deck_id: DECK_ID, slide_index: index, segments_json: segmentsJson, created_at: createdAt };
}

type Handle = (ctx: { request: Request }) => Promise<Response>;

interface ApiResult {
  status: number;
  text: string;
  body: { slide_index?: number; segments?: unknown; detail?: { code?: string; message?: string } };
}

async function call(handle: Handle, index: number): Promise<ApiResult> {
  const request = new Request(`https://example.test/functions/v1/app/api/decks/${DECK_ID}/lecture`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ slide_index: index })
  });
  const res = await handle({ request });
  const text = await res.text();
  let body: ApiResult["body"] = {};
  try {
    body = JSON.parse(text) as ApiResult["body"];
  } catch {
    body = {};
  }
  return { status: res.status, text, body };
}

async function flush(times = 6): Promise<void> {
  for (let i = 0; i < times; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
}

function writes(ops: string[]): string[] {
  return ops.filter((op) => op.startsWith("insert:") || op.startsWith("update:") || op.startsWith("delete:"));
}

function storedRow(db: FakeDb, index: number): Record<string, unknown> | undefined {
  return db.tables.lectures.find((r) => r.deck_id === DECK_ID && r.slide_index === index);
}

function storedVersion(db: FakeDb, index: number): number | null {
  const row = storedRow(db, index);
  if (!row) return null;
  const parsed = JSON.parse(String(row.segments_json)) as { version?: unknown };
  return typeof parsed.version === "number" ? parsed.version : null;
}

function warningOf(warnings: string[], event: string): Record<string, unknown> {
  const found = warnings.map(parseWarning).find((w) => w.event === event);
  if (!found) throw new Error(`缺少 ${event} 告警，实际：${warnings.join(" | ") || "（无）"}`);
  return found;
}

const metrics = { a: 0, b: 0, extra: 0 };

/* ============================== A 组 ============================== */

suite("A 讲稿缓存格式（readLectureCache）", () => {
  test("A01 旧数组缓存判为过期", () => {
    const read = readLectureCache(LEGACY_JSON, SLIDE);
    assertEqual(reasonOf(read), "stale:legacy_array", "旧数组必须判为旧版本");
    assertEqual(read.kind === "stale" ? read.version : -1, 1, "旧数组版本号");
    metrics.a += 1;
  });

  test("A02 新版本封装正常命中", () => {
    const read = readLectureCache(CURRENT_JSON, SLIDE);
    assertEqual(reasonOf(read), "hit", "当前版本应命中");
    assertEqual(JSON.stringify(segmentsOf(read)), JSON.stringify(LLM_SEGMENTS), "命中讲稿");
    metrics.a += 1;
  });

  test("A03 未知版本判为过期", () => {
    const read = readLectureCache(JSON.stringify({ version: 99, segments: LLM_SEGMENTS }), SLIDE);
    assertEqual(reasonOf(read), "stale:version_mismatch", "未知版本");
    assertEqual(read.kind === "stale" ? read.version : -1, 99, "记录的版本号");
    metrics.a += 1;
  });

  test("A04 version 缺失判为损坏", () => {
    const read = readLectureCache(JSON.stringify({ segments: LLM_SEGMENTS }), SLIDE);
    assertEqual(reasonOf(read), "invalid:version_missing", "缺少 version");
    metrics.a += 1;
  });

  test("A05 JSON 语法损坏判为损坏", () => {
    const read = readLectureCache('[{"text":"断了一半', SLIDE);
    assertEqual(reasonOf(read), "invalid:json_syntax", "JSON 语法错误");
    metrics.a += 1;
  });

  test("A06 JSON 为 null 判为损坏", () => {
    const read = readLectureCache("null", SLIDE);
    assertEqual(reasonOf(read), "invalid:not_object", "null 不是对象");
    metrics.a += 1;
  });

  test("A07 JSON 为字符串判为损坏", () => {
    const read = readLectureCache(JSON.stringify("讲稿"), SLIDE);
    assertEqual(reasonOf(read), "invalid:not_object", "字符串不是对象");
    metrics.a += 1;
  });

  test("A08 segments 不是数组判为损坏", () => {
    const read = readLectureCache(JSON.stringify({ version: LECTURE_CACHE_VERSION, segments: { a: 1 } }), SLIDE);
    assertEqual(reasonOf(read), "invalid:segments_not_array", "segments 必须是数组");
    metrics.a += 1;
  });

  test("A09 segment 不是对象判为损坏", () => {
    const read = readLectureCache(wrap(["讲稿"]), SLIDE);
    assertEqual(reasonOf(read), "invalid:segment_not_object", "segment 必须是对象");
    assertEqual(read.kind === "invalid" ? read.index : -1, 0, "出错下标");
    metrics.a += 1;
  });

  test("A10 target 不是字符串判为损坏", () => {
    const read = readLectureCache(wrap([{ text: "讲稿", target: 7 }]), SLIDE);
    assertEqual(reasonOf(read), "invalid:target_not_string", "target 必须是字符串");
    metrics.a += 1;
  });

  test("A11 text 不是字符串判为损坏", () => {
    const read = readLectureCache(wrap([{ text: 42, target: "title" }]), SLIDE);
    assertEqual(reasonOf(read), "invalid:text_not_string", "text 必须是字符串");
    metrics.a += 1;
  });

  test("A12 text 为空判为损坏", () => {
    const read = readLectureCache(wrap([{ text: "   ", target: "title" }]), SLIDE);
    assertEqual(reasonOf(read), "invalid:text_empty", "text 不能为空");
    metrics.a += 1;
  });

  test("A13 target 不属于当前页面判为损坏", () => {
    const read = readLectureCache(wrap([{ text: "讲稿", target: "point-9" }]), SLIDE);
    assertEqual(reasonOf(read), "invalid:target_not_in_dom", "非法 target");
    assertEqual(read.kind === "invalid" ? read.target : "", "point-9", "记录的非法 target");
    metrics.a += 1;
  });

  test("A14 重复 target 计数但不失效", () => {
    const read = readLectureCache(
      wrap([
        { text: "开场。", target: "title" },
        { text: "小结。", target: "title" }
      ]),
      SLIDE
    );
    assertEqual(reasonOf(read), "hit", "重复 target 不应让缓存失效");
    assertEqual(read.kind === "hit" ? read.duplicates : -1, 1, "重复次数");
    metrics.a += 1;
  });

  test("A15 超出段数上限判为损坏", () => {
    const many = Array.from({ length: 17 }, (_, i) => ({ text: `第${i}段。`, target: "title" }));
    const read = readLectureCache(wrap(many), SLIDE);
    assertEqual(reasonOf(read), "invalid:too_many_segments", "超过 16 段");
    metrics.a += 1;
  });

  test("A16 超出文本长度上限判为损坏", () => {
    const read = readLectureCache(wrap([{ text: "长".repeat(201), target: "title" }]), SLIDE);
    assertEqual(reasonOf(read), "invalid:text_too_long", "超过 200 字");
    metrics.a += 1;
  });

  test("A17 数据库列不是字符串判为损坏", () => {
    assertEqual(reasonOf(readLectureCache(null, SLIDE)), "invalid:not_string", "null 列");
    assertEqual(reasonOf(readLectureCache(123, SLIDE)), "invalid:not_string", "数字列");
    metrics.extra += 1;
  });

  test("A18 version 不是整数判为损坏", () => {
    const read = readLectureCache(JSON.stringify({ version: 2.5, segments: LLM_SEGMENTS }), SLIDE);
    assertEqual(reasonOf(read), "invalid:version_invalid", "非整数版本");
    metrics.extra += 1;
  });

  test("A19 空讲稿缓存：页面有可讲解元素时判为过期", () => {
    const read = readLectureCache(wrap([]), SLIDE);
    assertEqual(reasonOf(read), "stale:empty_but_refs_exist", "规则变化后不能继续返回空讲稿");
    metrics.extra += 1;
  });

  test("A20 空讲稿缓存：页面确实没有可讲解元素时命中", () => {
    const read = readLectureCache(wrap([]), SLIDE_NO_REFS);
    assertEqual(reasonOf(read), "hit", "无元素页面应命中空讲稿");
    assertEqual(segmentsOf(read).length, 0, "命中结果为空");
    metrics.extra += 1;
  });

  test("A21 命中结果只保留 text 与 target", () => {
    const read = readLectureCache(wrap([{ text: "讲稿。", target: "title", extra: "不应外泄" }]), SLIDE);
    assertEqual(JSON.stringify(segmentsOf(read)), JSON.stringify([{ text: "讲稿。", target: "title" }]), "多余字段被剥离");
    metrics.extra += 1;
  });

  test("A22 序列化写出当前版本封装", () => {
    const parsed = JSON.parse(serializeLectureCache(LLM_SEGMENTS)) as { version: number; segments: unknown };
    assertEqual(parsed.version, LECTURE_CACHE_VERSION, "版本号");
    assert(Array.isArray(parsed.segments), "segments 是数组");
    metrics.extra += 1;
  });
});

/* ============================== B 组 ============================== */

suite("B 讲稿缓存生成与读取（路由 + 假库 + 假 LLM）", () => {
  test("B01 新版本命中：不调用 LLM、不写库", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, CURRENT_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const res = await call(handle, 0);
      assertEqual(res.status, 200, "状态码");
      assertEqual(JSON.stringify(res.body.segments), JSON.stringify(LLM_SEGMENTS), "返回缓存讲稿");
      assertEqual(llm.calls, 0, "命中不应调用 LLM");
      assertEqual(writes(db.ops).length, 0, `命中不应写库：${db.ops.join(",")}`);
      record("cache.hit", { ops: db.ops });
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B02 旧版本命中：按页重新生成", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const captured = await captureWarnings(() => call(handle, 0));
      const res = captured.value;
      assertEqual(res.status, 200, "状态码");
      assertEqual(llm.calls, 1, "应重新生成一次");
      assertEqual(JSON.stringify(res.body.segments), JSON.stringify(LLM_SEGMENTS), "返回新讲稿");
      const stale = warningOf(captured.warnings, "lecture_cache_stale");
      assertEqual(stale.reason, "legacy_array", "过期原因");
      assertEqual(stale.cache_version, 1, "记录的旧版本号");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B03 重新生成后按新版本保存，API 仍返回裸数组", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const res = await call(handle, 0);
      assertEqual(res.status, 200, "状态码");
      assert(Array.isArray(res.body.segments), "segments 必须是数组");
      assert(!("version" in (res.body as Record<string, unknown>)), "响应不得带版本封装");
      assertEqual(storedVersion(db, 0), LECTURE_CACHE_VERSION, "缓存应写成当前版本");
      assertEqual(db.tables.lectures.length, 1, "不应产生重复行");
      assert(!db.ops.some((op) => op === "delete:lectures"), "不得删除缓存");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B04 新缓存再次读取不重复调用 LLM", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const first = await call(handle, 0);
      const second = await call(handle, 0);
      assertEqual(first.status, 200, "首次状态码");
      assertEqual(second.status, 200, "二次状态码");
      assertEqual(llm.calls, 1, "第二次读取不应再调用 LLM");
      assertEqual(JSON.stringify(second.body.segments), JSON.stringify(LLM_SEGMENTS), "二次返回一致");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B05 非法 target 缓存：重新生成", async () => {
    const db = createFakeDb({
      decks: [deckRow()],
      lectures: [cacheRow(0, wrap([{ text: "指向不存在的元素。", target: "point-9" }]))]
    });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const captured = await captureWarnings(() => call(handle, 0));
      assertEqual(captured.value.status, 200, "状态码");
      assertEqual(llm.calls, 1, "应重新生成");
      const invalid = warningOf(captured.warnings, "lecture_cache_invalid");
      assertEqual(invalid.reason, "target_not_in_dom", "失效原因");
      assertEqual(storedVersion(db, 0), LECTURE_CACHE_VERSION, "缓存已更新");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B06 损坏 JSON：重新生成而不是 500", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, '{"version":2,"segm')] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const captured = await captureWarnings(() => call(handle, 0));
      assertEqual(captured.value.status, 200, "状态码");
      assertEqual(llm.calls, 1, "应重新生成");
      const invalid = warningOf(captured.warnings, "lecture_cache_invalid");
      assertEqual(invalid.reason, "json_syntax", "失效原因");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B07 数据库读取失败：返回受控 503，不当作未命中", async () => {
    const db = createFakeDb({
      decks: [deckRow()],
      lectures: [cacheRow(0, CURRENT_JSON)],
      fail: [{ mode: "select", table: "lectures" }]
    });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const res = await call(handle, 0);
      assertEqual(res.status, 503, "状态码");
      assertEqual(res.body.detail?.code, "storage_error", "错误码");
      assert(!res.text.includes("postgres://"), "响应不得泄露连接信息");
      assertEqual(llm.calls, 0, "读取失败不应调用 LLM");
      assertEqual(writes(db.ops).length, 0, "读取失败不应写库");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B08 LLM 失败：不返回旧版本缓存，也不改写缓存", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    llm.status = 401;
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const res = await call(handle, 0);
      assertEqual(res.status, 503, "状态码");
      assertEqual(res.body.detail?.code, "llm_auth", "错误码");
      assert(!res.text.includes("旧版本讲稿"), "不得把旧讲稿返回前端");
      assertEqual(String(storedRow(db, 0)?.segments_json), LEGACY_JSON, "旧缓存保持原样");
      assert(!db.ops.some((op) => op === "delete:lectures"), "不得删除缓存");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B09 写入失败：不主动破坏已有缓存，仍返回新讲稿", async () => {
    const db = createFakeDb({
      decks: [deckRow()],
      lectures: [cacheRow(0, LEGACY_JSON)],
      fail: [{ mode: "update", table: "lectures" }]
    });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const captured = await captureWarnings(() => call(handle, 0));
      const res = captured.value;
      assertEqual(res.status, 200, "写入失败不应让请求失败");
      assertEqual(JSON.stringify(res.body.segments), JSON.stringify(LLM_SEGMENTS), "仍返回新讲稿");
      assertEqual(String(storedRow(db, 0)?.segments_json), LEGACY_JSON, "旧缓存未被破坏");
      assert(!db.ops.some((op) => op === "delete:lectures"), "不得删除缓存");
      const failed = warningOf(captured.warnings, "lecture_cache_write_failed");
      assertEqual(failed.cache_version, LECTURE_CACHE_VERSION, "日志带版本号");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B10 同一页并发请求：只生成一次", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    let release = (): void => {};
    llm.gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const first = call(handle, 0);
      const second = call(handle, 0);
      await flush();
      assertEqual(llm.calls, 1, "同一页并发只应生成一次");
      release();
      const [a, b] = await Promise.all([first, second]);
      assertEqual(a.status, 200, "请求 A 状态码");
      assertEqual(b.status, 200, "请求 B 状态码");
      assertEqual(JSON.stringify(a.body.segments), JSON.stringify(b.body.segments), "两个请求讲稿一致");
      assertEqual(db.tables.lectures.length, 1, "不产生重复行");
      assertEqual(storedVersion(db, 0), LECTURE_CACHE_VERSION, "缓存为当前版本");
      assert(!db.ops.some((op) => op === "delete:lectures"), "不得删除缓存");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B11 不同页并发请求：各自生成、互不干扰", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    let release = (): void => {};
    llm.gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const first = call(handle, 0);
      const second = call(handle, 2);
      await flush();
      assertEqual(llm.calls, 2, "不同页应各生成一次");
      release();
      const [a, b] = await Promise.all([first, second]);
      assertEqual(a.status, 200, "第 1 页状态码");
      assertEqual(b.status, 200, "第 3 页状态码");
      assertEqual(db.tables.lectures.length, 2, "两页各一条缓存");
      assertEqual(storedVersion(db, 0), LECTURE_CACHE_VERSION, "第 1 页缓存版本");
      assertEqual(storedVersion(db, 2), LECTURE_CACHE_VERSION, "第 3 页缓存版本");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B12 写入失败后的下一次读取：仍按页重新生成并成功保存", async () => {
    const fails: FakeFail[] = [{ mode: "update", table: "lectures" }];
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)], fail: fails });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const first = await call(handle, 0);
      assertEqual(first.status, 200, "首次状态码");
      assertEqual(storedVersion(db, 0), null, "写入失败后缓存仍是旧数组");
      fails.length = 0;
      const second = await call(handle, 0);
      assertEqual(second.status, 200, "二次状态码");
      assertEqual(llm.calls, 2, "第二次仍需重新生成");
      assertEqual(storedVersion(db, 0), LECTURE_CACHE_VERSION, "第二次写入成功");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B13 空 refs 页面：不调用 LLM", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const res = await call(handle, 1);
      assertEqual(res.status, 200, "状态码");
      assertEqual(llm.calls, 0, "没有可讲解元素时不应调用 LLM");
      assertEqual(JSON.stringify(res.body.segments), "[]", "返回空讲稿");
      assertEqual(storedVersion(db, 1), LECTURE_CACHE_VERSION, "空讲稿也按当前版本缓存");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B14 空 refs 页面：不生成伪 title 讲稿", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const res = await call(handle, 1);
      const segments = res.body.segments as LectureSegment[];
      assertEqual(segments.length, 0, "不得编造讲稿段落");
      assert(!segments.some((s) => s.target === "title"), "不得生成伪 title 段");
      const stored = JSON.parse(String(storedRow(db, 1)?.segments_json)) as { segments: unknown[] };
      assertEqual(stored.segments.length, 0, "缓存里也不得有伪讲稿");
    } finally {
      llm.restore();
    }
    metrics.b += 1;
  });

  test("B15 较早的请求不覆盖较晚写入的有效缓存", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    let release = (): void => {};
    llm.gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const pending = call(handle, 0);
      await flush();
      assertEqual(llm.calls, 1, "请求应已发起生成");
      // 模拟另一个实例在本次生成期间写入了更新的有效缓存
      const newer = serializeLectureCache([{ text: "另一个实例写入的讲稿。", target: "title" }]);
      db.tables.lectures[0] = cacheRow(0, newer, "2026-02-02T00:00:00.000Z");
      const captured = await captureWarnings(async () => {
        release();
        return pending;
      });
      assertEqual(captured.value.status, 200, "状态码");
      assertEqual(JSON.stringify(captured.value.body.segments), JSON.stringify(LLM_SEGMENTS), "仍返回本次生成的讲稿");
      assertEqual(String(storedRow(db, 0)?.segments_json), newer, "不得覆盖更新的缓存");
      const skipped = warningOf(captured.warnings, "lecture_cache_write_skipped");
      assertEqual(skipped.reason, "newer_cache_present", "跳过原因");
    } finally {
      llm.restore();
    }
    metrics.extra += 1;
  });

  test("B16 条件更新命中 0 行且缓存仍过期时，无条件覆盖", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    let release = (): void => {};
    llm.gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const pending = call(handle, 0);
      await flush();
      // 另一个实例只改了时间戳，内容仍是过期数组：不能因此永远不写缓存
      db.tables.lectures[0] = cacheRow(0, LEGACY_JSON, "2026-02-02T00:00:00.000Z");
      release();
      const res = await pending;
      assertEqual(res.status, 200, "状态码");
      assertEqual(storedVersion(db, 0), LECTURE_CACHE_VERSION, "应覆盖过期缓存");
    } finally {
      llm.restore();
    }
    metrics.extra += 1;
  });

  test("B17 结构化日志：带事件与定位字段，不含讲稿正文与凭证", async () => {
    const db = createFakeDb({ decks: [deckRow()], lectures: [cacheRow(0, LEGACY_JSON)] });
    const llm = installLlm({ segments: LLM_SEGMENTS });
    try {
      const handle = application({ db: db.client, storage: fakeStorage });
      const captured = await captureWarnings(() => call(handle, 0));
      const stale = warningOf(captured.warnings, "lecture_cache_stale");
      assertEqual(stale.deck_id, DECK_ID, "deck_id");
      assertEqual(stale.slide_index, 0, "slide_index");
      assertEqual(stale.cache_version, 1, "cache_version");
      assertEqual(stale.reason, "legacy_array", "reason");
      const joined = captured.warnings.join(" ");
      assert(!joined.includes("旧版本讲稿"), "日志不得包含缓存讲稿正文");
      assert(!joined.includes("再看要点一"), "日志不得包含新讲稿正文");
      assert(!joined.includes("test-key"), "日志不得包含凭证");
    } finally {
      llm.restore();
    }
    metrics.extra += 1;
  });
});

record("cache.tests", metrics);
