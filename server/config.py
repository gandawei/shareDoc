import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "shared-encryption-key-change-me")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data.db")
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "10080"))
