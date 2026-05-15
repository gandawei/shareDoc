import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def _require(key: str) -> str:
    val = os.getenv(key, "").strip()
    if not val:
        raise RuntimeError(f"缺少配置项: {key}，请在 .env 文件中设置")
    return val


DEEPSEEK_API_KEY = _require("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
FILE_SIZE_LIMIT_MB = int(os.getenv("FILE_SIZE_LIMIT_MB", "50"))
WATCH_FOLDER = _require("WATCH_FOLDER")
SERVER_URL = _require("SERVER_URL")
CLIENT_USERNAME = _require("CLIENT_USERNAME")
CLIENT_PASSWORD = _require("CLIENT_PASSWORD")

FILE_SIZE_LIMIT_BYTES = FILE_SIZE_LIMIT_MB * 1024 * 1024
SYNCED_DIR = os.path.join(WATCH_FOLDER, "已同步")
