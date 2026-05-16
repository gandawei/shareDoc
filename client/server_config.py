"""从服务端获取账号配置，上报 API 用量，获取加密的 API 密钥"""
import json
import logging
import requests

from . import config
from .crypto_utils import decrypt as _decrypt

logger = logging.getLogger(__name__)


class ServerConfig:
    def __init__(self, server_url: str, username: str, password: str):
        self.server_url = server_url.rstrip("/")
        self.username = username
        self.password = password
        self._token: str | None = None
        self._cache: dict = {}
        self._cache_expire = 0

    def _auth(self) -> bool:
        if self._token:
            return True
        try:
            resp = requests.post(
                f"{self.server_url}/api/auth/login",
                json={"username": self.username, "password": self.password},
                timeout=10,
            )
            if resp.status_code != 200:
                logger.error(f"ServerConfig 登录失败 ({resp.status_code}): {resp.text}")
                return False
            self._token = resp.json()["access_token"]
            return True
        except Exception as e:
            logger.error(f"ServerConfig 登录异常: {e}")
            return False

    def _headers(self) -> dict | None:
        if not self._auth():
            return None
        return {"Authorization": f"Bearer {self._token}"}

    def fetch(self) -> dict:
        """从服务端拉取当前账号的配置。失败时返回安全默认值（全部关闭）。"""
        import time
        now = time.time()
        if now - self._cache_expire < 60:
            return self._cache

        safe_default = {
            "enable_rename": False, "enable_rotate": False,
            "enable_upload": False, "file_size_limit_mb": 0,
        }

        try:
            hdrs = self._headers()
            if hdrs is None:
                return self._cache if self._cache else safe_default

            resp = requests.get(
                f"{self.server_url}/api/client/config",
                headers=hdrs,
                timeout=10,
            )
            if resp.status_code == 401:
                self._token = None
                hdrs = self._headers()
                if hdrs is None:
                    return self._cache if self._cache else safe_default
                resp = requests.get(
                    f"{self.server_url}/api/client/config",
                    headers=hdrs,
                    timeout=10,
                )
            if resp.status_code != 200:
                logger.warning(f"获取服务端配置失败 ({resp.status_code})")
                return self._cache if self._cache else safe_default

            self._cache = resp.json()
            self._cache_expire = now
            logger.info(
                f"服务端配置: rename={self._cache['enable_rename']} "
                f"rotate={self._cache['enable_rotate']} "
                f"upload={self._cache.get('enable_upload', True)} "
                f"limit={self._cache['file_size_limit_mb']}MB"
            )
        except Exception as e:
            logger.warning(f"获取服务端配置失败: {e}")
            if not self._cache:
                return safe_default

        return self._cache

    def report_usage(self, api_type: str):
        """上报一次 API 调用。"""
        try:
            resp = requests.post(
                f"{self.server_url}/api/client/report-usage",
                json={"api_type": api_type},
                headers=self._headers(),
                timeout=5,
            )
            if resp.status_code == 401:
                self._token = None
                self._auth()
                resp = requests.post(
                    f"{self.server_url}/api/client/report-usage",
                    json={"api_type": api_type},
                    headers=self._headers(),
                    timeout=5,
                )
        except Exception:
            pass  # 上报失败不影响主流程

    def fetch_secret_config(self) -> dict:
        """从服务端获取加密的 API 密钥配置，返回解密后的字典。"""
        try:
            hdrs = self._headers()
            if hdrs is None:
                return {}

            resp = requests.get(
                f"{self.server_url}/api/client/secret-config",
                headers=hdrs,
                timeout=10,
            )
            if resp.status_code == 401:
                self._token = None
                hdrs = self._headers()
                if hdrs is None:
                    return {}
                resp = requests.get(
                    f"{self.server_url}/api/client/secret-config",
                    headers=hdrs,
                    timeout=10,
                )
            if resp.status_code != 200:
                logger.warning(f"获取 API 密钥配置失败 ({resp.status_code})")
                return {}

            encrypted = resp.json().get("data", "")
            if not encrypted:
                return {}

            plain = _decrypt(encrypted, config.ENCRYPTION_KEY)
            cfg = json.loads(plain)
            logger.info("已从服务端获取 API 密钥配置")
            return cfg
        except Exception as e:
            logger.warning(f"获取 API 密钥配置失败: {e}")
            return {}
