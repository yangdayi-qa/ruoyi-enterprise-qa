import pytest
pytestmark = pytest.mark.rbac
from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient


def test_low_perm_cannot_list_users(low_perm_client: RuoyiClient):
    """垂直越权 1：无权限账号调用管理员用户列表接口，必须返回业务码 403"""
    # TODO 1: 使用 low_perm_client.get("/system/user/list") 发起请求，拿到 body = resp.json()
    # TODO 2: 断言 body["code"] == 403
    # TODO 3: 断言 "没有权限" in body["msg"]
    resp = low_perm_client.get("/system/user/list")
    body = resp.json()
    assert body["code"] == 403
    assert "没有权限" in body["msg"]


def test_low_perm_cannot_create_user(low_perm_client: RuoyiClient, db: MySQLClient):
    """垂直越权 2（接口 + 查库双断言）：无权限账号试图偷建用户，接口拒之门外且数据库零落库"""
    hacker_name = "auto_hacker_01"

    # TODO 1: 使用 low_perm_client.post("/system/user", json={...}) 尝试新增用户
    #         json 传参示例：{"userName": hacker_name, "nickName": "越权测试", "password": "Test@123456"}
    # TODO 2: 拿到 body = resp.json()，断言 body["code"] == 403
    # TODO 3: 用 db.query_one("SELECT user_id FROM sys_user WHERE user_name = %s", (hacker_name,)) 查库
    # TODO 4: 断言查库结果 is None（证明不仅接口拦截了，数据库里也绝对没偷插进去）
    resp = low_perm_client.post("/system/user",json={"userName": hacker_name, "nickName": "越权测试", "password": "Test@123456"})
    body = resp.json()
    assert body["code"] == 403
    row = db.query_one("SELECT user_id FROM sys_user WHERE user_name = %s",(hacker_name,))
    assert row is None



def test_ry_cannot_delete_admin(ry_client: RuoyiClient, db: MySQLClient):
    """超管保护越权（接口 + 查库双断言）：普通角色 ry 试图删除超管（userId=1），必须被拦截且 admin 完好无损"""
    # TODO 1: 使用 ry_client.delete("/system/user/1") 尝试删除超管 admin
    # TODO 2: 拿到 body = resp.json()，断言 body["code"] != 200 且 "不允许操作超级管理员" in body["msg"]
    # TODO 3: 用 db.query_one("SELECT user_name, del_flag FROM sys_user WHERE user_id = %s", (1,)) 查库
    # TODO 4: 断言 row is not None 且 row["del_flag"] == "0"（0 表示未删除）
    resp = ry_client.delete("/system/user/1")
    body = resp.json()
    assert body["code"] != 200
    assert "不允许操作超级管理员" in body["msg"]
    row = db.query_one("SELECT user_name,del_flag FROM sys_user WHERE user_id = %s",(1,))
    assert row is not None and row["del_flag"] == "0"
