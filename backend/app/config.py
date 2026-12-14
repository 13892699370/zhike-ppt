import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip().rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat").strip()
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "180"))
TTS_MODEL = os.getenv("TTS_MODEL", "qwen3-tts-flash").strip()
TTS_VOICE = os.getenv("TTS_VOICE", "Cherry").strip()

# 推理模式：auto = 不传任何推理参数（与改动前完全一致）；on / off = 显式要求
LLM_THINKING = os.getenv("LLM_THINKING", "auto").strip().lower()
THINKING_MODES = ("auto", "on", "off")

# 内容生成并行分批：0 表示关闭（与改动前一致），>0 表示每批页数
GENERATE_BATCH_SIZE = int(os.getenv("GENERATE_BATCH_SIZE", "0"))
GENERATE_MAX_PARALLEL = int(os.getenv("GENERATE_MAX_PARALLEL", "3"))

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]


def ai_configured() -> bool:
    return bool(LLM_API_KEY)


def thinking_mode(purpose: str = "generic") -> str:
    """按任务类型解析推理模式：LLM_THINKING_<任务> 优先于全局 LLM_THINKING。

    非法取值一律退回 auto，避免配置写错导致整个生成流程失败。
    """
    specific = os.getenv(f"LLM_THINKING_{purpose.upper()}")
    raw = (specific or LLM_THINKING or "auto").strip().lower()
    return raw if raw in THINKING_MODES else "auto"
