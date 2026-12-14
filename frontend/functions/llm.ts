import type { ChatJson } from "./types.ts";

export class LLMError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

interface EnvHolder {
  Deno?: { env: { get(name: string): string | undefined } };
  process?: { env: Record<string, string | undefined> };
}

export function env(name: string, fallback = ""): string {
  const g = globalThis as EnvHolder;
  let value: string | undefined;
  try {
    value = g.Deno?.env?.get(name);
  } catch {
    value = undefined;
  }
  if (value === undefined) value = g.process?.env?.[name];
  return (value ?? fallback).trim();
}

export function llmConfig() {
  return {
    key: env("LLM_API_KEY"),
    base: env("LLM_BASE_URL", "https://ws-f7y4d028kppsnkh4.cn-beijing.maas.aliyuncs.com/compatible-mode/v1").replace(/\/+$/, ""),
    model: env("LLM_MODEL", "deepseek-v4.1-flash"),
    timeout: Number.parseFloat(env("LLM_TIMEOUT", "180")) || 180,
    ttsModel: env("TTS_MODEL", "qwen3-tts-flash"),
    ttsVoice: env("TTS_VOICE", "Cherry")
  };
}

export function aiConfigured(): boolean {
  return Boolean(llmConfig().key);
}

// 推理模式：auto = 不传任何推理参数（与改动前完全一致）；on / off = 显式要求。
// 非法取值一律退回 auto，配置写错不会让生成失败。
export function thinkingMode(): string {
  const raw = env("LLM_THINKING", "auto").toLowerCase();
  return raw === "on" || raw === "off" ? raw : "auto";
}

function thinkingParam(mode: string): Record<string, unknown> | null {
  if (mode === "off") return { chat_template_kwargs: { enable_thinking: false } };
  if (mode === "on") return { chat_template_kwargs: { enable_thinking: true } };
  return null;
}

// 运行期缓存：已确认不接受推理参数的模型，之后不再传，避免每次都白跑一次 400
const UNSUPPORTED_THINKING_MODELS = new Set<string>();

function extractJson(text: string): Record<string, unknown> {
  let body = text.trim();
  const fence = body.match(/```(?:json)?\s*([\s\S]*?)```/);
  if (fence) body = fence[1].trim();
  const start = body.indexOf("{");
  const end = body.lastIndexOf("}");
  if (start === -1 || end === -1) {
    throw new LLMError("llm_bad_response", "AI 返回的内容不是有效 JSON，请重试。");
  }
  try {
    return JSON.parse(body.slice(start, end + 1)) as Record<string, unknown>;
  } catch (e) {
    throw new LLMError("llm_bad_response", `AI 返回的 JSON 解析失败：${e instanceof Error ? e.message : e}`);
  }
}

export const chatJson: ChatJson = async (system, user) => {
  const cfg = llmConfig();
  if (!cfg.key) {
    throw new LLMError(
      "ai_not_configured",
      "AI 尚未配置：请在站点设置的 Secrets 中填写 LLM_API_KEY（可选 LLM_BASE_URL、LLM_MODEL）后重新发布。"
    );
  }

  const payload: Record<string, unknown> = {
    model: cfg.model,
    messages: [
      { role: "system", content: system },
      { role: "user", content: user }
    ],
    temperature: 0.4,
    response_format: { type: "json_object" }
  };
  let thinking = UNSUPPORTED_THINKING_MODELS.has(cfg.model) ? null : thinkingParam(thinkingMode());
  const headers = {
    Authorization: `Bearer ${cfg.key}`,
    "Content-Type": "application/json"
  };
  const url = `${cfg.base}/chat/completions`;

  let resp: Response | null = null;
  let errorText: string | null = null;
  let retriedServer = false;
  try {
    // 上限 4 次：429/5xx 重试、response_format 不兼容重试、推理参数不兼容重试各占一次
    for (let attempt = 0; attempt < 4; attempt++) {
      const body: Record<string, unknown> = { ...payload };
      if (thinking) Object.assign(body, thinking);
      resp = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(cfg.timeout * 1000)
      });
      if (resp.status === 400) {
        errorText = await resp.text().catch(() => "");
        const lower = errorText.toLowerCase();        if (thinking && (lower.includes("thinking") || lower.includes("chat_template_kwargs"))) {
          // 该模型/接口不接受推理参数：记住并退回默认行为，绝不因此让生成失败
          UNSUPPORTED_THINKING_MODELS.add(cfg.model);
          thinking = null;
          continue;
        }
        if ("response_format" in payload) {
          delete payload.response_format;
          continue;
        }
        if (thinking) {
          UNSUPPORTED_THINKING_MODELS.add(cfg.model);
          thinking = null;
          continue;
        }
        break;
      }
      if (!retriedServer && (resp.status === 429 || resp.status >= 500)) {
        retriedServer = true;
        await new Promise((resolve) => setTimeout(resolve, 1500));
        continue;
      }
      break;
    }
  } catch (e) {
    if (e instanceof DOMException && (e.name === "TimeoutError" || e.name === "AbortError")) {
      throw new LLMError("llm_timeout", "AI 请求超时，请稍后重试。");
    }
    throw new LLMError("llm_unreachable", `无法连接 AI 服务：${e instanceof Error ? e.message : e}`);
  }

  if (!resp) throw new LLMError("llm_error", "AI 请求未能完成，请重试。");

  if (resp.status === 401 || resp.status === 403) {
    throw new LLMError("llm_auth", "AI API 密钥无效或无权限，请检查站点设置中的 LLM_API_KEY。");
  }
  if (resp.status === 429) {
    throw new LLMError("llm_rate_limit", "AI 服务限流或余额不足，请稍后重试或检查账户。");
  }
  if (resp.status !== 200) {
    const text = resp.status === 400 ? (errorText ?? "") : await resp.text().catch(() => "");
    throw new LLMError("llm_error", `AI 服务返回错误（HTTP ${resp.status}）：${text.slice(0, 200)}`);
  }

  let content: string;
  let finishReason: string | undefined;
  try {
    const data = (await resp.json()) as {
      choices?: { message?: { content?: string }; finish_reason?: string }[];
    };
    content = data.choices?.[0]?.message?.content ?? "";
    finishReason = data.choices?.[0]?.finish_reason;
    if (!content) throw new Error("empty content");
  } catch {
    throw new LLMError("llm_bad_response", "AI 返回格式异常，请重试。");
  }

  if (finishReason === "length") {
    throw new LLMError(
      "llm_truncated",
      "AI 输出超出长度限制被截断，请把课程主题描述得更聚焦，或减少页数后重试。"
    );
  }

  return extractJson(content);
};