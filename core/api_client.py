import os
from typing import Any, Optional
import requests
from core.redis_client import RedisClient


class RuoyiClient:
    """RuoYi-Vue 接口客户端：自动查 Redis 验证码登录，并持久化携带 JWT Token"""

    def __init__(self, base_url: Optional[str] = None):
        resolved_url = base_url or os.getenv("BASE_URL", "http://127.0.0.1:8080")
        self.base_url = resolved_url.rstrip("/")
        self.session = requests.Session()
        self.session.trust_env = False  # 屏蔽宿主机代理，避免访问本地靶场报错
        self.redis = RedisClient()
        self.token: str = ""

    def login(self, username: str, password: str) -> str:
        """获取验证码 -> 查 Redis 真实答案 -> 登录并将 JWT 写入默认请求头"""
        cap_resp = self.session.get(f"{self.base_url}/captchaImage", timeout=5)
        uuid = cap_resp.json()["uuid"]
        code = self.redis.get_captcha_code(uuid)

        resp = self.session.post(
            f"{self.base_url}/login",
            json={
                "username": username,
                "password": password,
                "code": code,
                "uuid": uuid,
            },
            timeout=5,
        )
        body = resp.json()
        if body.get("code") != 200 or "token" not in body:
            raise RuntimeError(f"用户 {username} 登录失败: {body}")

        token = body["token"]
        self.token = token
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        return token

    def get(self, path: str, params: Optional[dict] = None) -> requests.Response:
        return self.session.get(f"{self.base_url}{path}", params=params, timeout=5)

    def post(self, path: str, json: Optional[dict[str, Any]] = None) -> requests.Response:
        return self.session.post(f"{self.base_url}{path}", json=json, timeout=5)

    def put(self, path: str, json: Optional[dict[str, Any]] = None) -> requests.Response:
        return self.session.put(f"{self.base_url}{path}", json=json, timeout=5)

    def delete(self, path: str) -> requests.Response:
        return self.session.delete(f"{self.base_url}{path}", timeout=5)
