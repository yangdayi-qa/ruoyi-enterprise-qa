import os
import pytest
import requests
from jsonschema import validate
from core.redis_client import RedisClient
from schemas.auth_schema import LOGIN_SCHEMA, GET_INFO_SCHEMA

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8080")


def _login_and_get_token(username: str, password: str) -> dict:
    """辅助函数：拿验证码 -> 查 Redis 答案 -> 发真实登录请求"""
    session = requests.Session()
    session.trust_env = False  # 屏蔽宿主机代理，防连 127.0.0.1 报错

    cap_resp = session.get(f"{BASE_URL}/captchaImage", timeout=5)
    uuid = cap_resp.json()["uuid"]
    code = RedisClient().get_captcha_code(uuid)

    login_resp = session.post(
        f"{BASE_URL}/login",
        json={
            "username": username,
            "password": password,
            "code": code,
            "uuid": uuid,
        },
        timeout=5,
    )
    return login_resp.json()

@pytest.mark.smoke
def test_admin_login_contract():
    """契约校验：admin 带 Redis 验证码登录成功，响应结构完全符合 LOGIN_SCHEMA"""
    body = _login_and_get_token("admin", "admin123")
    validate(instance=body, schema=LOGIN_SCHEMA)


def test_get_info_contract():
    """契约校验：携带 JWT 查 /getInfo，结构符合 GET_INFO_SCHEMA 且含 admin 角色"""
    token = _login_and_get_token("admin", "admin123")["token"]
    session = requests.Session()
    session.trust_env = False

    resp = session.get(
        f"{BASE_URL}/getInfo",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5,
    )
    body = resp.json()
    validate(instance=body, schema=GET_INFO_SCHEMA)
    assert body["user"]["userName"] == "admin"
    assert "admin" in body["roles"]


def test_get_info_without_token_rejected():
    """鉴权校验：未携带 Token 访问 /getInfo，若依返回业务码 401"""
    session = requests.Session()
    session.trust_env = False
    resp = session.get(f"{BASE_URL}/getInfo", timeout=5)
    assert resp.json()["code"] == 401
