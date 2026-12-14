import { aiConfigured, llmConfig } from "./llm.ts";

export class TTSError extends Error {
  constructor(message: string) {
    super(message);
  }
}

export interface StorageLike {
  download(path: string): Promise<Response>;
  upload(path: string, bytes: Uint8Array, opts: { contentType: string; upsert: boolean }): Promise<unknown>;
  remove(paths: string[]): Promise<unknown>;
}

async function sha1(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function nativeBase(): string {
  let base = llmConfig().base;
  for (const suffix of ["/compatible-mode/v1", "/v1"]) {
    if (base.endsWith(suffix)) {
      base = base.slice(0, -suffix.length);
      break;
    }
  }
  return base;
}

export async function synthesize(text: string, storage?: StorageLike): Promise<Uint8Array> {
  text = text.trim();
  if (!text) throw new TTSError("讲稿文本为空。");
  const cfg = llmConfig();
  const key = await sha1(`${cfg.ttsModel}|${cfg.ttsVoice}|${text}`);
  const cachePath = `tts/${key}.wav`;

  if (storage) {
    try {
      const cached = await storage.download(cachePath);
      if (cached.ok) {
        const bytes = new Uint8Array(await cached.arrayBuffer());
        if (bytes.length) return bytes;
      } else {
        await cached.body?.cancel();
      }
    } catch {
      /* 缓存未命中时走合成 */
    }
  }

  if (!aiConfigured()) throw new TTSError("AI 尚未配置，无法合成语音。");

  const url = `${nativeBase()}/api/v1/services/aigc/multimodal-generation/generation`;
  const payload = {
    model: cfg.ttsModel,
    input: { text: text.slice(0, 600), voice: cfg.ttsVoice, language_type: "Chinese" }
  };
  const headers = {
    Authorization: `Bearer ${cfg.key}`,
    "Content-Type": "application/json"
  };

  let audio: Uint8Array;
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(60000)
    });
    if (resp.status !== 200) throw new TTSError(`语音合成服务返回 HTTP ${resp.status}。`);
    const data = (await resp.json()) as { output?: { audio?: { url?: string } } };
    const audioUrl = data.output?.audio?.url;
    if (!audioUrl) throw new TTSError("语音合成服务未返回音频。");
    const file = await fetch(audioUrl, { signal: AbortSignal.timeout(60000) });
    if (file.status !== 200) throw new TTSError("下载合成音频失败。");
    audio = new Uint8Array(await file.arrayBuffer());
    if (!audio.length) throw new TTSError("下载合成音频失败。");
  } catch (e) {
    if (e instanceof TTSError) throw e;
    if (e instanceof DOMException && (e.name === "TimeoutError" || e.name === "AbortError")) {
      throw new TTSError("语音合成服务连接超时，请稍后重试。");
    }
    throw new TTSError(`语音合成服务连接失败：${e instanceof Error ? e.message : e}`);
  }

  if (storage) {
    try {
      await storage.upload(cachePath, audio, { contentType: "audio/wav", upsert: true });
    } catch {
      /* 缓存写入失败不影响本次播放 */
    }
  }
  return audio;
}