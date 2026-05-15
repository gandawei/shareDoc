import logging
import time
import requests

logger = logging.getLogger(__name__)


class Uploader:
    def __init__(self, server_url: str, username: str, password: str):
        self.server_url = server_url.rstrip("/")
        self.username = username
        self.password = password
        self._token: str | None = None

    def _ensure_auth(self) -> bool:
        """登录服务端，返回是否成功。"""
        if self._token:
            return True
        try:
            resp = requests.post(
                f"{self.server_url}/api/auth/login",
                json={"username": self.username, "password": self.password},
                timeout=10,
            )
            if resp.status_code != 200:
                logger.error(f"登录失败 ({resp.status_code}): {resp.text}")
                return False
            self._token = resp.json()["access_token"]
            logger.info("已登录服务端")
            return True
        except Exception as e:
            logger.error(f"登录异常: {e}")
            return False

    def upload(self, filepath: str, filename: str, max_retries: int = 3) -> bool:
        """上传文件到服务端，返回是否成功。"""
        if not self._ensure_auth():
            return False

        for attempt in range(max_retries):
            try:
                with open(filepath, "rb") as f:
                    resp = requests.post(
                        f"{self.server_url}/api/files/upload",
                        files={"file": (filename, f, "application/pdf")},
                        headers={"Authorization": f"Bearer {self._token}"},
                        timeout=60,
                    )
                if resp.status_code == 401:
                    self._token = None
                    if not self._ensure_auth():
                        return False
                    continue
                if resp.status_code == 200:
                    logger.info(f"上传成功: {filename}")
                    return True
                logger.warning(f"上传失败 ({resp.status_code}): {resp.text}")
            except Exception as e:
                logger.warning(f"上传异常 (尝试 {attempt + 1}/{max_retries}): {e}")

            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)

        return False
