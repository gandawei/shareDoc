import os
import sys
from pathlib import Path
from dotenv import load_dotenv

if getattr(sys, "frozen", False):
    _base = Path(sys.executable).parent
else:
    _base = Path(__file__).resolve().parent

load_dotenv(_base / ".env")


def _require(key: str) -> str:
    val = os.getenv(key, "").strip()
    if not val:
        raise RuntimeError(f"缺少配置项: {key}，请在 .env 文件中设置")
    return val


def _bool(key: str, default: bool) -> bool:
    val = os.getenv(key, str(default)).strip().lower()
    return val in ("1", "true", "yes", "on")


# 百度 OCR
BAIDU_OCR_API_KEY = os.getenv("BAIDU_OCR_API_KEY", "")
BAIDU_OCR_SECRET_KEY = os.getenv("BAIDU_OCR_SECRET_KEY", "")

# DeepSeek（纯文本，用于总结 OCR 识别结果）
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

# 文件监视
FILE_SIZE_LIMIT_MB = int(os.getenv("FILE_SIZE_LIMIT_MB", "10"))
WATCH_FOLDER = _require("WATCH_FOLDER")
SERVER_URL = _require("SERVER_URL")
CLIENT_USERNAME = _require("CLIENT_USERNAME")
CLIENT_PASSWORD = _require("CLIENT_PASSWORD")

# 功能开关
ENABLE_RENAME = _bool("ENABLE_RENAME", True)
ENABLE_ROTATE = _bool("ENABLE_ROTATE", True)
CONSOLE_ENABLED = _bool("CONSOLE_ENABLED", True)

FILE_SIZE_LIMIT_BYTES = FILE_SIZE_LIMIT_MB * 1024 * 1024
SYNCED_DIR = os.path.join(WATCH_FOLDER, "已同步")
