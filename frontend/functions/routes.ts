import { CONTENT_SYSTEM, ContentError, mergeOutlineTitles, normalizeDeck, normalizeOutline, OUTLINE_SYSTEM, qualityControl } from "./content.ts";
import { generateLecture, warn } from "./lecture.ts";
import { LECTURE_CACHE_VERSION, readLectureCache, saveLectureCache } from "./lectureCache.ts";
import { aiConfigured, chatJson, LLMError } from "./llm.ts";
import { buildPptx } from "./pptx.ts";
import { synthesize, TTSError, type StorageLike } from "./tts.ts";
import type { Deck, DeckContent, LectureSegment, Slide } from "./types.ts";

export class AppError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

interface DbResult {
  data: Record<string, unknown>[] | null;
  error: { code?: string; message?: string } | null;
}

export interface DbQuery extends PromiseLike<DbResult> {
  select(columns: string): DbQuery;
  eq(column: string, value: unknown): DbQuery;
  order(column: string, opts: { ascending: boolean }): DbQuery;
  limit(n: number): DbQuery;
  insert(rows: Record<string, unknown> | Record<string, unknown>[]): DbQuery;
  update(values: Record<string, unknown>): DbQuery;
  delete(): DbQuery;
}

export interface DbClient {
  from(table: string): DbQuery;
}

const PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation";
const GUEST_OWNER = "guest";

function nowIso(): string {
  return new Date().toISOString();
}

function rows(result: DbResult): Record<string, unknown>[] {
  if (result.error) throw new AppError(503, "storage_error", "数据服务暂时不可用，请稍后重试。");
  return result.data ?? [];
}

async function readJson(request: Request): Promise<Record<string, unknown>> {
  const type = request.headers.get("content-type") ?? "";
  if (!type.startsWith("application/json")) throw new AppError(400, "invalid_input", "请求格式不正确。");
  const reader = request.body?.getReader();
  if (!reader) throw new AppError(400, "invalid_input", "请求格式不正确。");
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > 65536) {
        await reader.cancel();
        throw new AppError(413, "payload_too_large", "请求内容过长。");
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)) as Record<string, unknown>;
  } catch {
    throw new AppError(400, "invalid_input", "请求格式不正确。");
  }
}

function deckIdValid(id: string): boolean {
  return /^[a-zA-Z0-9]{1,32}$/.test(id);
}

function pptxPath(id: string): string {
  return `decks/${id}/course.pptx`;
}

export function application(deps: { db: DbClient; storage: StorageLike }) {
  const { db, storage } = deps;
  // 同一实例内同一页的讲稿生成合并成一次，避免并发请求重复调用模型；
  // 跨实例没有锁，仍可能各自生成一次（见报告的并发风险）。
  const inflightLectures = new Map<string, Promise<LectureSegment[]>>();

  async function getRow(id: string): Promise<Record<string, unknown>> {
    if (!deckIdValid(id)) throw new AppError(404, "not_found", "课件不存在。");
    const found = rows(await db.from("decks").select("*").eq("id", id).limit(1));
    if (!found.length) throw new AppError(404, "not_found", "课件不存在或已被删除。");
    return found[0];
  }

  function deckResponse(row: Record<string, unknown>): Deck {
    return {
      id: String(row.id),
      title: String(row.title),
      subtitle: (row.subtitle as string | null) ?? undefined,
      audience: String(row.audience ?? ""),
      prompt: String(row.prompt ?? ""),
      slides: JSON.parse(String(row.slides_json)) as Slide[],
      created_at: String(row.created_at)
    };
  }

  async function handle(request: Request, path: string): Promise<Response> {
    if (path === "/api/health" && request.method === "GET") {
      return Response.json({ status: "ok", ai_configured: aiConfigured() });
    }

    if (path === "/api/decks" && request.method === "GET") {
      const all = rows(
        await db.from("decks").select("id,title,subtitle,audience,slide_count,created_at,updated_at,slides_json")
          .order("updated_at", { ascending: false }).limit(200)
      );
      return Response.json({
        decks: all.map((r) => {
          const slides = JSON.parse(String(r.slides_json)) as Slide[];
          return {
            id: r.id, title: r.title, subtitle: r.subtitle, audience: r.audience,
            slide_count: r.slide_count, created_at: r.created_at, updated_at: r.updated_at,
            cover_slide: slides[0] ?? null
          };
        })
      });
    }

    if (path === "/api/generate" && request.method === "POST") {
      const body = await readJson(request);
      const prompt = typeof body.prompt === "string" ? body.prompt.trim() : "";
      if (prompt.length < 2 || prompt.length > 500) {
        throw new AppError(400, "invalid_input", "课程主题需为 2~500 个字符。");
      }
      if (!aiConfigured()) {
        throw new AppError(503, "ai_not_configured", "AI 尚未配置：请在站点设置的 Secrets 中填写 LLM_API_KEY（可选 LLM_BASE_URL、LLM_MODEL）后重新发布。");
      }

      let outline;
      try {
        outline = normalizeOutline(await chatJson(OUTLINE_SYSTEM, `教师输入：${prompt}`));
      } catch (e) {
        if (e instanceof LLMError) throw new AppError(503, e.code, e.message);
        throw new AppError(502, "llm_bad_response", "AI 生成的大纲格式不符合要求，请重试。");
      }

      let deck: DeckContent;
      try {
        const contentUser =
          `教师原始输入：${prompt}\n\n` +
          `已确认的课程大纲（slides 数量、顺序、layout 必须保持一致）：\n` +
          JSON.stringify(outline);
        deck = normalizeDeck(await chatJson(CONTENT_SYSTEM, contentUser));
      } catch (e) {
        if (e instanceof LLMError) throw new AppError(503, e.code, e.message);
        throw new AppError(502, "llm_bad_response", "AI 生成的课件内容格式不符合要求，请重试。");
      }

      if (!deck.title) deck.title = outline.title;
      if (!deck.audience) deck.audience = outline.audience;
      deck.slides[0].layout = "cover";
      deck = mergeOutlineTitles(deck, outline);
      deck = await qualityControl(deck, chatJson);
      deck = mergeOutlineTitles(deck, outline);
      deck.slides[0].layout = "cover";

      const id = crypto.randomUUID().replace(/-/g, "").slice(0, 12);
      let bytes: Uint8Array;
      try {
        bytes = buildPptx(deck);
      } catch (e) {
        throw new AppError(500, "pptx_error", `PPTX 文件生成失败：${e instanceof Error ? e.message : e}`);
      }
      try {
        await storage.upload(pptxPath(id), bytes, { contentType: PPTX_MIME, upsert: true });
      } catch {
        throw new AppError(503, "storage_error", "课件文件保存失败，请稍后重试。");
      }

      const createdAt = nowIso();
      const inserted = rows(
        await db.from("decks").insert({
          id, owner_id: GUEST_OWNER, title: deck.title, subtitle: deck.subtitle ?? null,
          audience: deck.audience, prompt, slide_count: deck.slides.length,
          slides_json: JSON.stringify(deck.slides), created_at: createdAt, updated_at: createdAt
        }).select("id")
      );
      if (!inserted.length) throw new AppError(503, "storage_error", "课程保存失败，请稍后重试。");

      return Response.json({
        id, title: deck.title, subtitle: deck.subtitle ?? null, audience: deck.audience,
        prompt, slides: deck.slides, created_at: createdAt
      });
    }

    const deckMatch = path.match(/^\/api\/decks\/([a-zA-Z0-9]{1,32})$/);
    if (deckMatch) {
      const id = deckMatch[1];
      if (request.method === "GET") return Response.json(deckResponse(await getRow(id)));

      if (request.method === "PATCH") {
        const row = await getRow(id);
        const body = await readJson(request);
        const title = typeof body.title === "string" ? body.title.trim() : "";
        if (title.length < 1 || title.length > 60) {
          throw new AppError(400, "invalid_input", "课程名称需为 1~60 个字符。");
        }
        const updatedAt = nowIso();
        // 先把 PPTX 重建出来，成功后再改库：重建失败时课件名与下载文件保持一致
        let pptx: Uint8Array;
        try {
          const content = normalizeDeck({
            title, subtitle: row.subtitle ?? undefined, audience: String(row.audience ?? ""),
            slides: JSON.parse(String(row.slides_json))
          });
          pptx = buildPptx(content);
        } catch (e) {
          if (e instanceof AppError) throw e;
          throw new AppError(500, "pptx_error", `重命名后重建 PPTX 失败：${e instanceof Error ? e.message : String(e)}`);
        }
        const updated = rows(
          await db.from("decks").update({ title, updated_at: updatedAt }).eq("id", id).select("id")
        );
        if (!updated.length) throw new AppError(404, "not_found", "课件不存在或已被删除。");
        try {
          await storage.upload(pptxPath(id), pptx, { contentType: PPTX_MIME, upsert: true });
        } catch (e) {
          if (e instanceof AppError) throw e;
          throw new AppError(500, "pptx_error", `重命名后重建 PPTX 失败：${e instanceof Error ? e.message : e}`);
        }
        return Response.json({ id, title, updated_at: updatedAt });
      }

      if (request.method === "DELETE") {
        await getRow(id);
        rows(await db.from("decks").delete().eq("id", id).select("id"));
        rows(await db.from("lectures").delete().eq("deck_id", id).select("deck_id"));
        try {
          await storage.remove([pptxPath(id)]);
        } catch {
          /* 文件缺失不影响删除结果 */
        }
        return Response.json({ ok: true });
      }
      throw new AppError(405, "method_not_allowed", "请求方法不支持。");
    }

    const downloadMatch = path.match(/^\/api\/decks\/([a-zA-Z0-9]{1,32})\/download$/);
    if (downloadMatch && request.method === "GET") {
      const deck = deckResponse(await getRow(downloadMatch[1]));
      let file: Response;
      try {
        file = await storage.download(pptxPath(deck.id));
      } catch {
        throw new AppError(404, "not_found", "PPTX 文件不存在。");
      }
      if (!file.ok) {
        await file.body?.cancel();
        throw new AppError(404, "not_found", "PPTX 文件不存在。");
      }
      const safeTitle = deck.title.replace(/[\\/:*?"<>|]/g, "").trim() || "智课PPT课件";
      return new Response(file.body, {
        headers: {
          "content-type": PPTX_MIME,
          "content-disposition": `attachment; filename="zhike.pptx"; filename*=UTF-8''${encodeURIComponent(safeTitle + ".pptx")}`,
          "cache-control": "no-store",
          "x-content-type-options": "nosniff"
        }
      });
    }

    const lectureMatch = path.match(/^\/api\/decks\/([a-zA-Z0-9]{1,32})\/lecture$/);
    if (lectureMatch && request.method === "POST") {
      const row = await getRow(lectureMatch[1]);
      const slides = JSON.parse(String(row.slides_json)) as Slide[];
      const body = await readJson(request);
      const index = body.slide_index;
      if (typeof index !== "number" || !Number.isInteger(index) || index < 0 || index > 30) {
        throw new AppError(400, "invalid_input", "页码不正确。");
      }
      if (index >= slides.length) throw new AppError(404, "not_found", "页码超出范围。");
      const slide = slides[index];
      const deckId = String(row.id);

      // 读取失败由 rows() 抛出 503，绝不能当成缓存未命中。
      const cached = rows(
        await db.from("lectures").select("segments_json,created_at")
          .eq("deck_id", deckId).eq("slide_index", index).limit(1)
      );
      const priorRow = cached.length ? cached[0] : null;
      if (priorRow) {
        const read = readLectureCache(priorRow.segments_json, slide);
        if (read.kind === "hit") {
          if (read.duplicates) {
            warn("lecture_cache_duplicate_targets", {
              deck_id: deckId, slide_index: index, cache_version: read.version, duplicates: read.duplicates
            });
          }
          // 对前端始终返回裸 segments 数组，缓存里的版本封装不外泄。
          return Response.json({ slide_index: index, segments: read.segments });
        }
        warn(read.kind === "stale" ? "lecture_cache_stale" : "lecture_cache_invalid", {
          deck_id: deckId,
          slide_index: index,
          cache_version: read.version,
          reason: read.reason,
          ...(read.kind === "invalid" && read.index !== undefined ? { segment_index: read.index } : {}),
          ...(read.kind === "invalid" && read.target ? { target: read.target } : {})
        });
      }

      const prevTitle = index > 0 ? slides[index - 1].title : "";
      const nextTitle = index + 1 < slides.length ? slides[index + 1].title : "";
      let segments: LectureSegment[];
      try {
        const key = `${deckId}:${index}`;
        const running = inflightLectures.get(key);
        if (running) {
          segments = await running;
        } else {
          const pending = generateLecture(
            String(row.title), String(row.audience ?? ""), slide, prevTitle, nextTitle, chatJson
          );
          inflightLectures.set(key, pending);
          try {
            segments = await pending;
          } finally {
            if (inflightLectures.get(key) === pending) inflightLectures.delete(key);
          }
        }
      } catch (e) {
        if (e instanceof LLMError) throw new AppError(503, e.code, e.message);
        throw e;
      }

      const write = await saveLectureCache(db, deckId, index, slide, segments, priorRow);
      if (write.status !== "saved") {
        warn(write.status === "skipped" ? "lecture_cache_write_skipped" : "lecture_cache_write_failed", {
          deck_id: deckId,
          slide_index: index,
          cache_version: LECTURE_CACHE_VERSION,
          reason: write.reason
        });
      }
      return Response.json({ slide_index: index, segments });
    }

    if (path === "/api/tts" && request.method === "POST") {
      const body = await readJson(request);
      const text = typeof body.text === "string" ? body.text : "";
      if (text.trim().length < 1 || text.length > 600) {
        throw new AppError(400, "invalid_input", "讲稿文本需为 1~600 个字符。");
      }
      let audio: Uint8Array;
      try {
        audio = await synthesize(text, storage);
      } catch (e) {
        if (e instanceof TTSError) throw new AppError(503, "tts_error", e.message);
        throw e;
      }
      return new Response(audio, {
        headers: { "content-type": "audio/wav", "cache-control": "no-store" }
      });
    }

    if (
      path === "/api/health" || path === "/api/decks" || path === "/api/generate" ||
      path === "/api/tts" || deckMatch || downloadMatch || lectureMatch
    ) {
      throw new AppError(405, "method_not_allowed", "请求方法不支持。");
    }
    throw new AppError(404, "not_found", "接口不存在。");
  }

  return async (ctx: { request: Request }): Promise<Response> => {
    const request = ctx.request;
    const pathname = new URL(request.url).pathname;
    const match = pathname.match(/^\/(?:functions\/v1\/)?(?:app|app-d[0-9a-f]{32})(\/.*)?$/);
    if (!match) return Response.json({ detail: { code: "not_found", message: "接口不存在。" } }, { status: 404 });
    const path = match[1] || "/";
    try {
      return await handle(request, path);
    } catch (e) {
      if (e instanceof AppError) {
        return Response.json({ detail: { code: e.code, message: e.message } }, { status: e.status });
      }
      if (e instanceof LLMError) {
        return Response.json({ detail: { code: e.code, message: e.message } }, { status: 503 });
      }
      if (e instanceof ContentError) {
        return Response.json({ detail: { code: "llm_bad_response", message: "AI 生成的课件内容格式不符合要求，请重试。" } }, { status: 502 });
      }
      if (e instanceof TTSError) {
        return Response.json({ detail: { code: "tts_error", message: e.message } }, { status: 503 });
      }
      return Response.json({ detail: { code: "error", message: "服务暂时不可用，请稍后重试。" } }, { status: 500 });
    }
  };
}