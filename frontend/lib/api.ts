import type { Deck, DeckSummary, JobState, LectureSegment } from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class GenerateError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

function headers(json = true): Record<string, string> {
  return json ? { "Content-Type": "application/json" } : {};
}

async function parseError(res: Response): Promise<GenerateError> {
  try {
    const body = await res.json();
    const d = body?.detail;
    if (d && typeof d === "object" && d.code) {
      return new GenerateError(d.code, d.message || "请求失败");
    }
    if (typeof d === "string") return new GenerateError("error", d);
    if (Array.isArray(d) && d[0]?.msg) {
      // FastAPI 校验错误会带 "Value error, " 前缀，直接展示给用户不自然
      return new GenerateError("invalid_input", String(d[0].msg).replace(/^Value error,\s*/, ""));
    }
  } catch {
    /* fallthrough */
  }
  if (res.status === 502 || res.status === 504) {
    return new GenerateError(
      "gateway_timeout",
      "网关响应超时，课件可能仍在生成。请稍后在「最近的课程」中查看，若没有再重试。"
    );
  }
  return new GenerateError("error", `请求失败（HTTP ${res.status}）`);
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { ...headers(!(init?.body instanceof FormData)), ...(init?.headers || {}) }
    });
  } catch (e) {
    const name = e instanceof Error ? e.name : "";
    if (name === "AbortError") {
      throw new GenerateError("aborted", "已取消本次请求。");
    }
    if (name === "TimeoutError") {
      throw new GenerateError("timeout", "请求超时，请稍后重试。");
    }
    throw new GenerateError(
      "backend_unreachable",
      API_BASE.startsWith("http://localhost") || API_BASE.startsWith("http://127.0.0.1")
        ? "无法连接后端服务，请确认 FastAPI 已在 " + API_BASE + " 启动。"
        : "无法连接站点服务，请稍后重试。"
    );
  }
  if (!res.ok) throw await parseError(res);
  return res;
}

export async function generateDeck(prompt: string, signal?: AbortSignal, taskId?: string): Promise<Deck> {
  const res = await request("/api/generate", {
    method: "POST",
    body: JSON.stringify(taskId ? { prompt, task_id: taskId } : { prompt }),
    signal
  });
  return res.json();
}

export function newTaskId(): string {
  const bytes = new Uint8Array(6);
  if (typeof crypto !== "undefined" && crypto.getRandomValues) {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i += 1) bytes[i] = Math.floor(Math.random() * 256);
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function fetchJob(taskId: string, signal?: AbortSignal): Promise<JobState> {
  const res = await request(`/api/jobs/${taskId}`, { cache: "no-store", signal });
  return res.json();
}

export async function cancelJob(taskId: string): Promise<void> {
  await request(`/api/jobs/${taskId}/cancel`, { method: "POST" });
}

export async function fetchDeck(id: string): Promise<Deck> {
  const res = await request(`/api/decks/${id}`, { cache: "no-store" });
  return res.json();
}

export async function listDecks(): Promise<DeckSummary[]> {
  const res = await request("/api/decks", { cache: "no-store" });
  const data = await res.json();
  return data.decks || [];
}

export async function renameDeck(id: string, title: string): Promise<void> {
  await request(`/api/decks/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ title })
  });
}

export async function deleteDeck(id: string): Promise<void> {
  await request(`/api/decks/${id}`, { method: "DELETE" });
}

export async function fetchLecture(
  id: string,
  slideIndex: number,
  signal?: AbortSignal
): Promise<LectureSegment[]> {
  const timeout = AbortSignal.timeout(120000);
  const merged =
    signal && typeof AbortSignal.any === "function"
      ? AbortSignal.any([signal, timeout])
      : signal ?? timeout;
  const res = await request(`/api/decks/${id}/lecture`, {
    method: "POST",
    body: JSON.stringify({ slide_index: slideIndex }),
    signal: merged
  });
  const data = (await res.json()) as unknown;
  const segments = data && typeof data === "object" ? (data as { segments?: unknown }).segments : undefined;
  // 讲稿结构由服务端保证；这里只在边界上挡住异常响应，避免把非法数据当成讲稿播放。
  if (!Array.isArray(segments) || segments.some((s) => !isSegment(s))) {
    throw new GenerateError("invalid_response", "讲稿数据格式不正确，请稍后重试。");
  }
  return segments as LectureSegment[];
}

function isSegment(value: unknown): boolean {
  if (!value || typeof value !== "object") return false;
  const seg = value as { text?: unknown; target?: unknown };
  return typeof seg.text === "string" && seg.text.length > 0 && typeof seg.target === "string";
}

export async function fetchTtsBlob(text: string): Promise<Blob> {
  const res = await request("/api/tts", {
    method: "POST",
    body: JSON.stringify({ text }),
    signal: AbortSignal.timeout(25000)
  });
  return res.blob();
}

export function downloadUrl(id: string): string {
  return `${API_BASE}/api/decks/${id}/download`;
}

export async function fetchHealth(): Promise<{ ai_configured: boolean }> {
  try {
    const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
    if (!res.ok) return { ai_configured: false };
    return res.json();
  } catch {
    return { ai_configured: false };
  }
}
