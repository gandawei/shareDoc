"""从服务端获取账号配置，上报 API 用量"""
import logging
import requests

logger = logging.getLogger(__name__)


class ServerConfig:
    def __init__(self, server_url: str, username: str, password: str):
        self.server_url = server_url.rstrip("/")
        self.username = username
        self.password = password
        self._token: str | None = None
        self._cache: dict = {}
        self._cache_expire = 0

    def _auth(self):
        if self._token:
            return
        resp = requests.post(
            f"{self.server_url}/api/auth/login",
            json={"username": self.username, "password": self.password},
            timeout=10,
        )
        resp.raise_for_status()
        self._token = resp.json()["access_token"]

    def _headers(self):
        self._auth()
        return {"Authorization": f"Bearer {self._token}"}

    def fetch(self) -> dict:
        """从服务端拉取当前账号的配置。"""
        import time
        now = time.time()
        if now - self._cache_expire < 60:  # 缓存 60 秒
            return self._cache

        try:
            resp = requests.get(
                f"{self.server_url}/api/client/config",
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code == 401:
                self._token = None
                self._auth()
                resp = requests.get(
                    f"{self.server_url}/api/client/config",
                    headers=self._headers(),
                    timeout=10,
                )
            resp.raise_for_status()
            self._cache = resp.json()
            self._cache_expire = now
            logger.info(f"服务端配置: rename={self._cache['enable_rename']} rotate={self._cache['enable_rotate']} limit={self._cache['file_size_limit_mb']}MB")
        except Exception as e:
            logger.warning(f"获取服务端配置失败: {e}")
            if not self._cache:
                return {"enable_rename": True, "enable_rotate": True, "file_size_limit_mb": 10}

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
