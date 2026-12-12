import json
import logging
import os
import time
from typing import Any, Optional

import allure
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from core.redis_client import RedisClient

logger = logging.getLogger("ruoyi.api")


class RuoyiClient:
    """RuoYi-Vue 接口客户端：自动查 Redis 验证码登录、退避重试、结构化日志与 Allure 报文证据链"""

    def __init__(self, base_url: Optional[str] = None, timeout: int = 10):
        resolved_url = base_url or os.getenv("BASE_URL", "http://127.0.0.1:8080")
        self.base_url = resolved_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.trust_env = False  # 屏蔽宿主机代理，避免访问本地靶场报错

        # 仅对 502/503/504 瞬时网关抖动做指数退避重试，不对 4xx 业务错盲目重试
        retry = Retry(
            total=2,
            backoff_factor=0.3,
            status_forcelist=[502, 503, 504],
            allowed_methods=["GET", "POST", "PUT", "DELETE"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

        self.redis = RedisClient()
        self.token: str = ""

    def _attach_allure(self, method: str, url: str, resp: requests.Response, elapsed_ms: float) -> None:
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or "text/" in content_type:
            preview = resp.text[:2000]
        else:
            preview = f"<binary {content_type}, {len(resp.content)} bytes>"
        payload = {
            "request": f"{method} {url}",
            "status_code": resp.status_code,
            "elapsed_ms": round(elapsed_ms, 1),
            "response": preview,
        }
        allure.attach(
            json.dumps(payload, ensure_ascii=False, indent=2),
            name=f"{method} {url.replace(self.base_url, '')} [{resp.status_code}]",
            attachment_type=allure.attachment_type.JSON,
        )

    def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        url = f"{self.base_url}/{path.lstrip('/')}"
        kwargs.setdefault("timeout", self.timeout)
        start = time.perf_counter()
        resp = self.session.request(method.upper(), url, **kwargs)
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info("%s %s -> %s (%.1fms)", method.upper(), url, resp.status_code, elapsed_ms)
        self._attach_allure(method.upper(), url, resp, elapsed_ms)
        return resp

    def login(self, username: str, password: str) -> str:
        """获取验证码 -> 查 Redis 真实答案 -> 登录并将 JWT 写入默认请求头"""
        cap_resp = self.get("/captchaImage")
        uuid = cap_resp.json()["uuid"]
        code = self.redis.get_captcha_code(uuid)

        resp = self.post(
            "/login",
            json={
                "username": username,
                "password": password,
                "code": code,
                "uuid": uuid,
            },
        )
        body = resp.json()
        if body.get("code") != 200 or "token" not in body:
            raise RuntimeError(f"用户 {username} 登录失败: {body}")

        token = body["token"]
        self.token = token
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        return token

    def get(self, path: str, params: Optional[dict] = None, **kwargs: Any) -> requests.Response:
        return self.request("GET", path, params=params, **kwargs)

    def post(self, path: str, json: Optional[dict[str, Any]] = None, **kwargs: Any) -> requests.Response:
        return self.request("POST", path, json=json, **kwargs)

    def put(self, path: str, json: Optional[dict[str, Any]] = None, **kwargs: Any) -> requests.Response:
        return self.request("PUT", path, json=json, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("DELETE", path, **kwargs)
