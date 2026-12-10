import pytest
from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient
from utils.data_factory import build_user_payload

@pytest.mark.smoke
@pytest.mark.crud
def test_user_crud_lifecycle_with_db_check(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_users: list,
):
    """完整闭环：Faker 动态造数 -> 新增用户 -> MySQL 断言落库与 BCrypt 加密 -> 停用 -> 查库确认 -> yield 自动清理"""
    payload = build_user_payload()
    username = payload["userName"]
    # 先登记到清理清单：哪怕下面某行 assert 标红中断，yield 后置也会帮你删干净！
    cleanup_users.append(username)

    # TODO 1: 调用 admin_client.post("/system/user", json=payload) 新增用户
    #         拿到 body = resp.json()，断言 body["code"] == 200（附带 f"实际响应: {body}"）

    # TODO 2: 用 db.query_one 查询该用户落库记录：
    #         SELECT user_id, user_name, password, status FROM sys_user WHERE user_name = %s
    #         断言：
    #         - row is not None
    #         - row["password"] != payload["password"]（密码绝不能明文落库！）
    #         - row["password"].startswith("$2a$")（确认若依用 BCrypt 加密存储）

    # TODO 3: 调用 admin_client.put("/system/user/changeStatus", json={"userId": row["user_id"], "status": "1"})
    #         断言响应 body["code"] == 200

    # TODO 4: 再查一次库（查 status 字段），断言数据库里的 status 真的变成了 "1"（已停用）
    resp = admin_client.post("/system/user",json = payload)
    body = resp.json()
    assert body["code"] == 200,f"实际响应：{body}"
    row = db.query_one("SELECT user_id,user_name,password,status FROM sys_user WHERE user_name = %s",(username,))
    assert row is not None
    assert row["password"] != payload["password"]
    assert row["password"].startswith("$2a$")
    disable_resp = admin_client.put("/system/user/changeStatus",json={"userId": row["user_id"], "status": "1"},)
    assert disable_resp.json()["code"] == 200
    updated = db.query_one("SELECT status FROM sys_user WHERE user_id = %s",(row["user_id"],))
    assert updated is not None and updated["status"] == "1"


def test_duplicate_username_rejected(
    admin_client: RuoyiClient,
    cleanup_users: list,
):
    """异常用例：同一个动态账号重复提交新增，第 2 次必须被业务拦截（登录账号已存在）"""
    payload = build_user_payload()
    cleanup_users.append(payload["userName"])

    # TODO 1: 第 1 次调用 admin_client.post("/system/user", json=payload)，断言返回 code == 200
    # TODO 2: 第 2 次用同一个 payload 再发一次 post("/system/user", json=payload)
    # TODO 3: 断言第 2 次返回的 body["code"] != 200 且 "登录账号已存在" in body["msg"]
    resp = admin_client.post("/system/user",json=payload)
    body = resp.json()
    assert body["code"] == 200
    resp2 = admin_client.post("/system/user",json=payload)
    body2 = resp2.json()
    assert body2["code"] != 200
    assert "登录账号已存在" in body2["msg"]
