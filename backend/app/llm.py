import asyncio
import json
import re
import time
from typing import Any, Callable, Dict, Optional, Set

import httpx

from . import config


class LLMError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# 运行期缓存：已确认不支持推理参数的模型，之后不再传，避免每次都白跑一次 400
_UNSUPPORTED_THINKING_MODELS: Set[str] = set()

CallCallback = Callable[..., None]


def _extract_json(text: str) -> Dict[str, Any]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("llm_bad_response", "AI 返回的内容不是有效 JSON，请重试。")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise LLMError("llm_bad_response", f"AI 返回的 JSON 解析失败：{e}") from e


def _thinking_param(mode: str) -> Optional[Dict[str, Any]]:
    """auto 不传任何参数，保持与改动前完全一致的请求体。"""
    if mode == "off":
        return {"chat_template_kwargs": {"enable_thinking": False}}
    if mode == "on":
        return {"chat_template_kwargs": {"enable_thinking": True}}
    return None


async def chat_json(
    system: str,
    user: str,
    *,
    purpose: str = "generic",
    on_call: Optional[CallCallback] = None,
) -> Dict[str, Any]:
    if not config.ai_configured():
        raise LLMError(
            "ai_not_configured",
            "AI 尚未配置：请在 backend/.env 中填写 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 后重启后端。",
        )

    model = config.LLM_MODEL
    mode = config.thinking_mode(purpose)
    thinking = None if model in _UNSUPPORTED_THINKING_MODELS else _thinking_param(mode)
    payload: Dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {config.LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    url = f"{config.LLM_BASE_URL}/chat/completions"

    started = time.perf_counter()
    retries = 0
    thinking_applied = thinking is not None
    resp: Optional[httpx.Response] = None
    error_code: Optional[str] = None
    retried_server = False

    def emit(ok: bool, code: Optional[str] = None, usage: Optional[Dict[str, Any]] = None) -> None:
        if on_call is None:
            return
        u = usage or {}
        completion_details = u.get("completion_tokens_details") or {}
        prompt_details = u.get("prompt_tokens_details") or {}
        on_call(
            purpose=purpose,
            model=model,
            thinking_mode=mode,
            thinking_applied=thinking_applied,
            ms=(time.perf_counter() - started) * 1000,
            ok=ok,
            retries=retries,
            prompt_tokens=u.get("prompt_tokens"),
            completion_tokens=u.get("completion_tokens"),
            reasoning_tokens=completion_details.get("reasoning_tokens"),
            cached_prompt_tokens=prompt_details.get("cached_tokens"),
            error_code=code,
        )

    try:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT) as client:
            # 上限 4 次：429/5xx 重试、response_format 不兼容重试、推理参数不兼容重试各占一次
            for attempt in range(4):
                body = dict(payload)
                if thinking is not None:
                    body.update(thinking)
                try:
                    resp = await client.post(url, json=body, headers=headers)
                except httpx.TimeoutException as e:
                    raise LLMError("llm_timeout", "AI 请求超时，请稍后重试。") from e
                except httpx.HTTPError as e:
                    raise LLMError("llm_unreachable", f"无法连接 AI 服务：{e}") from e

                if resp.status_code == 400:
                    text = (resp.text or "").lower()
                    if thinking is not None and ("thinking" in text or "chat_template_kwargs" in text):
                        # 该模型/接口不接受推理参数：记住并退回默认行为，绝不因此让生成失败
                        _UNSUPPORTED_THINKING_MODELS.add(model)
                        thinking = None
                        thinking_applied = False
                        retries += 1
                        continue
                    if "response_format" in payload:
                        # 部分兼容接口不支持 response_format，去掉后重试一次
                        payload.pop("response_format", None)
                        retries += 1
                        continue
                    if thinking is not None:
                        _UNSUPPORTED_THINKING_MODELS.add(model)
                        thinking = None
                        thinking_applied = False
                        retries += 1
                        continue
                    break
                if not retried_server and (resp.status_code == 429 or resp.status_code >= 500):
                    # 与改动前一致：服务端错误只重试一次
                    retried_server = True
                    retries += 1
                    await asyncio.sleep(1.5)
                    continue
                break
    except LLMError as e:
        error_code = e.code
        emit(False, error_code)
        raise

    if resp is None:  # 理论上不会发生，兜底避免 None 解引用
        emit(False, "llm_error")
        raise LLMError("llm_error", "AI 请求未能完成，请重试。")

    if resp.status_code in (401, 403):
        error_code = "llm_auth"
        emit(False, error_code)
        raise LLMError("llm_auth", "AI API 密钥无效或无权限，请检查 backend/.env 中的 LLM_API_KEY。")
    if resp.status_code == 429:
        error_code = "llm_rate_limit"
        emit(False, error_code)
        raise LLMError("llm_rate_limit", "AI 服务限流或余额不足，请稍后重试或检查账户。")
    if resp.status_code != 200:
        error_code = "llm_error"
        emit(False, error_code)
        raise LLMError("llm_error", f"AI 服务返回错误（HTTP {resp.status_code}）：{resp.text[:200]}")

    try:
        data = resp.json()
        choice = data["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, ValueError) as e:
        error_code = "llm_bad_response"
        emit(False, error_code)
        raise LLMError("llm_bad_response", "AI 返回格式异常，请重试。") from e

    usage = data.get("usage") or {}
    if choice.get("finish_reason") == "length":
        error_code = "llm_truncated"
        emit(False, error_code, usage)
        raise LLMError(
            "llm_truncated",
            "AI 输出超出长度限制被截断，请把课程主题描述得更聚焦，或减少页数后重试。",
        )

    try:
        result = _extract_json(content)
    except LLMError as e:
        error_code = e.code
        emit(False, error_code, usage)
        raise

    emit(True, None, usage)
    return result
