"""ToB 银行/企业级会话安全专项：Redis Token 销毁 + 管理员在线强退踢人 + 5 次输错防爆破锁定"""

from calendar import c
import uuid

import allure
import pytest

from core.api_client import RuoyiClient
from core.redis_client import RedisClient

pytestmark = pytest.mark.session_security


def _create_temp_user(admin_client: RuoyiClient, cleanup_users: list):
    """动态创建一个临时测试用户（由 cleanup_users 自动物理清理）"""
    username = f"qa_sess_{uuid.uuid4().hex[:8]}"
    password = "Test@123456"
    cleanup_users.append(username)
    resp = admin_client.post(
        "/system/user",
        json={
            "userName": username,
            "nickName": "会话风控号",
            "password": password,
            "deptId": 105,
            "status": "0",
            "roleIds": [],
            "postIds": [],
        },
    )
    assert resp.json().get("code") == 200, f"创建临时用户失败: {resp.text}"
    return username, password


def _attempt_login_raw(client: RuoyiClient, rds: RedisClient, username: str, password: str) -> dict:
    """原始登录发包（不抛异常，方便测试输错密码或锁定后的真实返回码与提示）"""
    cap = client.get("/captchaImage").json()
    code = rds.get_captcha_code(cap["uuid"])
    resp = client.post(
        "/login",
        json={
            "username": username,
            "password": password,
            "code": code,
            "uuid": cap["uuid"],
        },
    )
    return resp.json()


@allure.feature("Redis 会话生命周期与安全风控")
@allure.story("主动退出登录：销毁 Redis login_tokens 并拒绝旧 JWT")
def test_logout_revokes_redis_token_and_rejects_old_jwt(
    admin_client: RuoyiClient,
    rds: RedisClient,
    cleanup_users: list,
):
    """参考示范用例：验证 /logout 后 Redis 会话键立即删除，旧 Token 再访问必须返 401"""
    username, password = _create_temp_user(admin_client, cleanup_users)

    user_client = RuoyiClient()
    user_client.login(username, password)

    online = admin_client.get("/monitor/online/list", params={"userName": username}).json()
    assert online["code"] == 200 and online["total"] >= 1
    token_id = online["rows"][0]["tokenId"]
    assert rds.exists(f"login_tokens:{token_id}") is True

    # 主动注销退出
    assert user_client.post("/logout").json()["code"] == 200

    # 接口 + Redis 双层断言：会话键已销毁，且拿着旧 JWT 调 /getInfo 被 401 拦截
    assert rds.exists(f"login_tokens:{token_id}") is False
    assert user_client.get("/getInfo").json()["code"] == 401


@allure.feature("Redis 会话生命周期与安全风控")
@allure.story("管理员在线强退（踢人）：即时销毁目标用户 Redis 会话")
def test_admin_force_logout_kicks_online_user(
    admin_client: RuoyiClient,
    rds: RedisClient,
    cleanup_users: list,
):
    """验证：管理员调用 DELETE /monitor/online/{tokenId} 强退某用户后，Redis 会话立刻失效，该用户下次请求返 401"""
    username, password = _create_temp_user(admin_client, cleanup_users)

    victim_client = RuoyiClient()
    victim_client.login(username, password)

    online = admin_client.get("/monitor/online/list", params={"userName": username}).json()
    assert online["code"] == 200 and online["total"] >= 1
    token_id = online["rows"][0]["tokenId"]
    assert rds.exists(f"login_tokens:{token_id}") is True

    # TODO 1: 完成管理员强退 + Redis/接口双层断言：
    #   (a) 管理员强退该会话：kick_body = admin_client.delete(f"/monitor/online/{token_id}").json()
    #       断言 kick_body["code"] == 200
    #   (b) 断言 Redis 中会话键已被清除：rds.exists(f"login_tokens:{token_id}") is False
    #   (c) 断言被踢用户拿着原 JWT 请求 /getInfo 立即失效：victim_client.get("/getInfo").json()["code"] == 401
    kick_client = admin_client.delete(f"/monitor/online/{token_id}").json()
    assert kick_client["code"] == 200
    assert rds.exists(f"login_tokens:{token_id}") is False
    assert victim_client.get("/getInfo").json()["code"] == 401

@allure.feature("Redis 会话生命周期与安全风控")
@allure.story("密码防爆破风控：连错 5 次触发 Redis 计数锁定 10 分钟")
def test_login_brute_force_locks_account_after_five_failures(
    admin_client: RuoyiClient,
    rds: RedisClient,
    cleanup_users: list,
):
    """验证：同一账号连续 5 次输入错误密码后，Redis 写入 pwd_err_cnt=5，第 6 次即使输入正确密码仍被拦截锁定"""
    username, password = _create_temp_user(admin_client, cleanup_users)
    lock_key = f"pwd_err_cnt:{username}"
    client = RuoyiClient()

    try:
        # TODO 2: 完成以下 3 步防爆破风控验证：
        #   (a) 用 for _ in range(5): 连续调用 5 次 _attempt_login_raw(client, rds, username, "WrongPwd!999")
        #       每次断言返回的 body["code"] == 500
        #   (b) 查 Redis 计数器：断言 rds.get(lock_key) == "5"
        #   (c) 第 6 次故意输入【正确密码】password 调用 _attempt_login_raw(client, rds, username, password)
        #       断言 locked_body["code"] == 500 且 "锁定10分钟" in locked_body["msg"]
        for _ in range(5):
            body = _attempt_login_raw(client,rds,username,"WrongPwd!999")
            assert body["code"] == 500

        assert rds.get(lock_key) == "5"
        locked_body = _attempt_login_raw(client,rds,username,password)
        assert locked_body["code"] == 500 and "锁定10分钟" in locked_body["msg"]
    finally:
        # 无论成功失败都精准清理 Redis 风控锁定键，绝不污染环境
        rds.delete(lock_key)
