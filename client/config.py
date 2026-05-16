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


# 加密密钥（与服务端一致）
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "shared-encryption-key-change-me")

# API 密钥从服务端获取（存储在 self._secret_cache 中）
# 以下仅为默认值，实际运行时会从服务端拉取并覆盖
BAIDU_OCR_API_KEY = ""
BAIDU_OCR_SECRET_KEY = ""
DEEPSEEK_API_KEY = ""
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# 文件监视
WATCH_FOLDER = _require("WATCH_FOLDER")
SERVER_URL = _require("SERVER_URL")
CLIENT_USERNAME = _require("CLIENT_USERNAME")
CLIENT_PASSWORD = _require("CLIENT_PASSWORD")

# 控制台窗口
CONSOLE_ENABLED = _bool("CONSOLE_ENABLED", True)

SYNCED_DIR = os.path.join(WATCH_FOLDER, "已同步")
