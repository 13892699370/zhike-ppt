"""TTS 语音合成：复用现有大模型服务商的 qwen3-tts 原生接口。
返回音频字节并按文本缓存；无词级时间戳，前端按段播放事件同步高亮。"""

import hashlib
import json
from pathlib import Path

import httpx

from . import config

CACHE_DIR = config.DATA_DIR / "tts_cache"
CACHE_DIR.mkdir(exist_ok=True)

MAX_CACHE_FILES = 400
MAX_CACHE_BYTES = 200 * 1024 * 1024


def _prune_cache() -> None:
    """缓存按文本哈希命名，无法随课件删除，因此用容量上限淘汰最旧的文件。"""
    files = sorted(CACHE_DIR.glob("*.wav"), key=lambda p: p.stat().st_mtime)
    total = sum(p.stat().st_size for p in files)
    while len(files) > MAX_CACHE_FILES or total > MAX_CACHE_BYTES:
        victim = files.pop(0)
        total -= victim.stat().st_size
        victim.unlink(missing_ok=True)


class TTSError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _native_base() -> str:
    base = config.LLM_BASE_URL
    for suffix in ("/compatible-mode/v1", "/v1"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return base


async def synthesize(text: str) -> Path:
    text = text.strip()
    if not text:
        raise TTSError("讲稿文本为空。")
    key = hashlib.sha1(f"{config.TTS_MODEL}|{config.TTS_VOICE}|{text}".encode("utf-8")).hexdigest()
    cached = CACHE_DIR / f"{key}.wav"
    if cached.exists():
        return cached

    if not config.ai_configured():
        raise TTSError("AI 尚未配置，无法合成语音。")

    url = f"{_native_base()}/api/v1/services/aigc/multimodal-generation/generation"
    payload = {
        "model": config.TTS_MODEL,
        "input": {"text": text[:600], "voice": config.TTS_VOICE, "language_type": "Chinese"},
    }
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code != 200:
                raise TTSError(f"语音合成服务返回 HTTP {resp.status_code}。")
            data = resp.json()
            audio_url = data.get("output", {}).get("audio", {}).get("url")
            if not audio_url:
                raise TTSError("语音合成服务未返回音频。")
            audio = await client.get(audio_url)
            if audio.status_code != 200 or not audio.content:
                raise TTSError("下载合成音频失败。")
    except httpx.HTTPError as e:
        raise TTSError(f"语音合成服务连接失败：{e}") from e
    except (ValueError, KeyError) as e:
        raise TTSError("语音合成服务返回格式异常。") from e

    cached.write_bytes(audio.content)
    _prune_cache()
    return cached