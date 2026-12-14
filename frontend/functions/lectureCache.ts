import { allowedTargets, MAX_SEGMENTS, MAX_TEXT_LENGTH } from "./lecture.ts";
import type { DbClient, DbQuery } from "./routes.ts";
import type { LectureSegment, Slide } from "./types.ts";

/** 讲稿缓存格式版本。改动 segments 的结构、字段含义或 target 规则时必须递增：
 *  旧缓存会被判为过期并按页重新生成，而不是被当成当前版本直接返回。 */
export const LECTURE_CACHE_VERSION = 2;

const MAX_LOGGED_TARGET_LENGTH = 64;

export type LectureCacheStaleReason =
  | "legacy_array"
  | "version_mismatch"
  | "empty_but_refs_exist";

export type LectureCacheInvalidReason =
  | "not_string"
  | "json_syntax"
  | "not_object"
  | "version_missing"
  | "version_invalid"
  | "segments_not_array"
  | "too_many_segments"
  | "segment_not_object"
  | "target_not_string"
  | "text_not_string"
  | "text_empty"
  | "text_too_long"
  | "target_not_in_dom";

export type LectureCacheRead =
  | { kind: "hit"; segments: LectureSegment[]; version: number; duplicates: number }
  | { kind: "stale"; reason: LectureCacheStaleReason; version: number | null }
  | {
      kind: "invalid";
      reason: LectureCacheInvalidReason;
      version: number | null;
      index?: number;
      target?: string;
    };

export type LectureCacheWrite =
  | { status: "saved" }
  | { status: "skipped"; reason: "newer_cache_present" }
  | { status: "failed"; reason: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function truncate(value: string): string {
  return value.length > MAX_LOGGED_TARGET_LENGTH
    ? `${value.slice(0, MAX_LOGGED_TARGET_LENGTH)}…`
    : value;
}

/** 读取并校验一条讲稿缓存。
 *
 *  判定顺序：非字符串 / JSON 语法错误 / 非对象 → 损坏；数组 → 旧版本；
 *  version 缺失或非整数 → 损坏；version 不等于当前版本 → 过期；
 *  当前版本再逐段校验结构、target 是否属于本页真实元素、段数与文本长度上限。
 *  任何一项不通过都不返回给前端，也不把非法 target 改写成别的 target。
 *
 *  重复 target 只计数不失效：讲稿允许同一元素被讲多次（开场与小结都可以是 title），
 *  若判为非法，每次请求都会重新生成，反而造成无意义的模型调用。 */
export function readLectureCache(raw: unknown, slide: Slide): LectureCacheRead {
  if (typeof raw !== "string") {
    return { kind: "invalid", reason: "not_string", version: null };
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { kind: "invalid", reason: "json_syntax", version: null };
  }

  if (Array.isArray(parsed)) {
    return { kind: "stale", reason: "legacy_array", version: 1 };
  }
  if (!isRecord(parsed)) {
    return { kind: "invalid", reason: "not_object", version: null };
  }

  const version = parsed["version"];
  if (typeof version !== "number") {
    return { kind: "invalid", reason: "version_missing", version: null };
  }
  if (!Number.isInteger(version)) {
    return { kind: "invalid", reason: "version_invalid", version: null };
  }
  if (version !== LECTURE_CACHE_VERSION) {
    return { kind: "stale", reason: "version_mismatch", version };
  }

  const segments = parsed["segments"];
  if (!Array.isArray(segments)) {
    return { kind: "invalid", reason: "segments_not_array", version };
  }
  if (segments.length > MAX_SEGMENTS) {
    return { kind: "invalid", reason: "too_many_segments", version };
  }

  const allowed = new Set(allowedTargets(slide));
  const clean: LectureSegment[] = [];
  const seen = new Set<string>();
  let duplicates = 0;

  for (let i = 0; i < segments.length; i += 1) {
    const seg: unknown = segments[i];
    if (!isRecord(seg)) {
      return { kind: "invalid", reason: "segment_not_object", version, index: i };
    }
    const target = seg["target"];
    if (typeof target !== "string") {
      return { kind: "invalid", reason: "target_not_string", version, index: i };
    }
    const text = seg["text"];
    if (typeof text !== "string") {
      return { kind: "invalid", reason: "text_not_string", version, index: i };
    }
    if (!text.trim()) {
      return { kind: "invalid", reason: "text_empty", version, index: i };
    }
    if (text.length > MAX_TEXT_LENGTH) {
      return { kind: "invalid", reason: "text_too_long", version, index: i };
    }
    if (!allowed.has(target)) {
      return { kind: "invalid", reason: "target_not_in_dom", version, index: i, target: truncate(target) };
    }
    if (seen.has(target)) duplicates += 1;
    seen.add(target);
    clean.push({ text, target });
  }

  // 缓存为空但本页现在有可讲解元素：说明规则变了，不能继续返回空讲稿。
  if (!clean.length && allowed.size) {
    return { kind: "stale", reason: "empty_but_refs_exist", version };
  }

  return { kind: "hit", segments: clean, version, duplicates };
}

export function serializeLectureCache(segments: LectureSegment[]): string {
  return JSON.stringify({ version: LECTURE_CACHE_VERSION, segments });
}

interface Attempt {
  ok: boolean;
  rows: Record<string, unknown>[];
  errorCode: string;
}

async function attempt(query: DbQuery): Promise<Attempt> {
  try {
    const result = await query;
    if (result.error) {
      return { ok: false, rows: [], errorCode: String(result.error.code ?? "unknown") };
    }
    return { ok: true, rows: result.data ?? [], errorCode: "" };
  } catch (e) {
    return { ok: false, rows: [], errorCode: e instanceof Error ? e.name : "exception" };
  }
}

function createdAtOf(row: Record<string, unknown> | null): string | null {
  if (!row) return null;
  const value = row["created_at"];
  return typeof value === "string" ? value : null;
}

/** 保存讲稿缓存，且绝不主动删除已有行。
 *
 *  平台数据库客户端只暴露 select/eq/order/limit/insert/update/delete，
 *  没有 upsert、没有事务，也没有可用的唯一约束接口，因此：
 *  - 已有行时用「created_at 等于本次读到的那一行」做条件更新，0 行即说明
 *    别的请求已经写入更新的缓存，此时不覆盖，避免较早的结果盖掉较晚的结果；
 *  - 没有任何删除操作，写入失败时旧缓存原样保留；
 *  - 0 行或插入失败时会重新读取确认，只有确认对方写入的是有效当前版本缓存才放弃写入。 */
export async function saveLectureCache(
  db: DbClient,
  deckId: string,
  slideIndex: number,
  slide: Slide,
  segments: LectureSegment[],
  priorRow: Record<string, unknown> | null
): Promise<LectureCacheWrite> {
  const values = {
    segments_json: serializeLectureCache(segments),
    created_at: new Date().toISOString()
  };
  const scoped = (query: DbQuery): DbQuery => query.eq("deck_id", deckId).eq("slide_index", slideIndex);

  const insert = (): Promise<Attempt> =>
    attempt(
      db.from("lectures").insert({ deck_id: deckId, slide_index: slideIndex, ...values }).select("deck_id")
    );
  const update = (createdAt: string | null): Promise<Attempt> => {
    let query = scoped(db.from("lectures").update(values));
    if (createdAt !== null) query = query.eq("created_at", createdAt);
    return attempt(query.select("deck_id"));
  };
  const reread = async (): Promise<{ ok: boolean; row: Record<string, unknown> | null }> => {
    const fresh = await attempt(
      scoped(db.from("lectures").select("segments_json,created_at")).limit(1)
    );
    return { ok: fresh.ok, row: fresh.ok && fresh.rows.length ? fresh.rows[0] : null };
  };
  const newerCachePresent = async (): Promise<boolean> => {
    const fresh = await reread();
    if (!fresh.ok || !fresh.row) return false;
    return readLectureCache(fresh.row["segments_json"], slide).kind === "hit";
  };

  if (priorRow) {
    const updated = await update(createdAtOf(priorRow));
    if (updated.ok && updated.rows.length) return { status: "saved" };
    if (!updated.ok) return { status: "failed", reason: `update_${updated.errorCode}` };
    // 条件更新命中 0 行：先确认是不是别的请求写入了更新的有效缓存。
    if (await newerCachePresent()) return { status: "skipped", reason: "newer_cache_present" };
    const retry = await update(null);
    if (retry.ok && retry.rows.length) return { status: "saved" };
    if (!retry.ok) return { status: "failed", reason: `update_${retry.errorCode}` };
  }

  const inserted = await insert();
  if (inserted.ok && inserted.rows.length) return { status: "saved" };
  if (inserted.ok) return { status: "failed", reason: "insert_no_rows" };
  // 插入失败可能是并发插入撞上唯一约束：对方若已写入有效缓存就不再抢写。
  if (await newerCachePresent()) return { status: "skipped", reason: "newer_cache_present" };
  const fallback = await update(null);
  if (fallback.ok && fallback.rows.length) return { status: "saved" };
  return { status: "failed", reason: `insert_${inserted.errorCode}` };
}
