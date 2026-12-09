import pytest
from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient


@pytest.fixture(scope="session")
def db() -> MySQLClient:
    """全局 MySQL 客户端夹具，用于落库断言与脏数据清理"""
    return MySQLClient()


@pytest.fixture(scope="session")
def admin_client() -> RuoyiClient:
    """超级管理员（admin）已登录客户端"""
    client = RuoyiClient()
    client.login("admin", "admin123")
    return client


@pytest.fixture(scope="session")
def ry_client() -> RuoyiClient:
    """若依内置普通角色（ry，部门数据权限受限）已登录客户端"""
    client = RuoyiClient()
    client.login("ry", "admin123")
    return client


@pytest.fixture(scope="session")
def low_perm_client(admin_client: RuoyiClient, db: MySQLClient):
    """
    零菜单权限测试账号夹具（用于验证 Spring Security @PreAuthorize 的 403 垂直越权拦截）：
    1. 前置防御清理 + 由 admin 创建一个不挂任何角色的测试账号 auto_qa_noperm
    2. 用该账号登录并 yield 给用例使用
    3. 所有用例跑完后，自动从数据库物理清理，保证环境零污染、可重复执行
    """
    username = "auto_qa_noperm"
    password = "Test@123456"

    # 前置防御性清理：防止上次中途中断残留同名账号导致创建冲突
    db.execute("DELETE FROM sys_user WHERE user_name = %s", (username,))

    resp = admin_client.post(
        "/system/user",
        json={
            "userName": username,
            "nickName": "无权限测试号",
            "password": password,
            "deptId": 105,
            "status": "0",
            "roleIds": [],
            "postIds": [],
        },
    )
    assert resp.json().get("code") == 200, f"创建零权限测试账号失败: {resp.json()}"

    client = RuoyiClient()
    client.login(username, password)
    yield client

    # 后置清理：用例全部结束后删除临时测试账号
    db.execute("DELETE FROM sys_user WHERE user_name = %s", (username,))


@pytest.fixture(scope="function")
def cleanup_users(db: MySQLClient):
    """
    用例级后置清理夹具（防脏数据核心机制）：
    用例把新创建的 userName append 进列表，哪怕中途 assert 标红失败，
    Pytest 依然会执行 yield 之后的清理代码，并确认库内零残留！
    """
    created_usernames = []
    yield created_usernames

    for username in created_usernames:
        db.execute("DELETE FROM sys_user WHERE user_name = %s", (username,))
        leftover = db.query_one(
            "SELECT user_id FROM sys_user WHERE user_name = %s", (username,)
        )
        assert leftover is None, f"后置清理失败，测试账号残留: {username}"

