import os
from pathlib import Path

import allure
import pytest
from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient
from core.redis_client import RedisClient

TRACES_DIR = Path(__file__).resolve().parent.parent / "traces"


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """记录用例执行阶段结果，供 UI 夹具判定是否需要附加失败截图与 Trace 回放包"""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


def _attach_ui_failure_artifacts(request, context, page) -> None:
    """失败时自动保存全屏截图 + Playwright Trace Viewer (.zip) 并挂载到 Allure；成功静默丢弃"""
    rep_call = getattr(request.node, "rep_call", None)
    if rep_call and rep_call.failed:
        png = page.screenshot(full_page=True)
        allure.attach(png, name="UI 失败全屏截图", attachment_type=allure.attachment_type.PNG)
        TRACES_DIR.mkdir(parents=True, exist_ok=True)
        trace_file = TRACES_DIR / f"{request.node.name}.zip"
        context.tracing.stop(path=str(trace_file))
        allure.attach(
            trace_file.read_bytes(),
            name="Playwright Trace 回放包 (.zip)",
            attachment_type="application/zip",
            extension="zip",
        )
    else:
        context.tracing.stop()


@pytest.fixture(scope="session")
def db() -> MySQLClient:
    """全局 MySQL 客户端夹具，用于落库断言与脏数据清理"""
    return MySQLClient()


@pytest.fixture(scope="session")
def rds() -> RedisClient:
    """全局 Redis 客户端夹具，用于会话 Token 与风控计数双层断言"""
    return RedisClient()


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
def low_perm_client(admin_client: RuoyiClient, db: MySQLClient, worker_id: str):
    """
    零菜单权限测试账号夹具（用于验证 Spring Security @PreAuthorize 的 403 垂直越权拦截）：
    1. 前置防御清理 + 由 admin 创建一个不挂任何角色的测试账号 auto_qa_noperm
    2. 用该账号登录并 yield 给用例使用
    3. 所有用例跑完后，自动从数据库物理清理，保证环境零污染、可重复执行
    """
    username = "auto_qa_noperm"
    password = "Test@123456"
    username = f"auto_qa_noperm_{worker_id}"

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
        db.execute(
            "DELETE FROM sys_user_role WHERE user_id IN (SELECT user_id FROM sys_user WHERE user_name = %s)",
            (username,),
        )
        db.execute("DELETE FROM sys_user WHERE user_name = %s", (username,))
        leftover = db.query_one(
            "SELECT user_id FROM sys_user WHERE user_name = %s", (username,)
        )
        assert leftover is None, f"后置清理失败，测试账号残留: {username}"


@pytest.fixture(scope="function")
def cleanup_roles(db: MySQLClient):
    """
    角色级联清理夹具：
    按外键逻辑顺序清理 sys_user_role -> sys_role_menu -> sys_role，确保零残留！
    """
    created_role_keys = []
    yield created_role_keys

    for role_key in created_role_keys:
        row = db.query_one("SELECT role_id FROM sys_role WHERE role_key = %s", (role_key,))
        if row:
            rid = row["role_id"]
            db.execute("DELETE FROM sys_user_role WHERE role_id = %s", (rid,))
            db.execute("DELETE FROM sys_role_menu WHERE role_id = %s", (rid,))
            db.execute("DELETE FROM sys_role WHERE role_id = %s", (rid,))
        leftover = db.query_one("SELECT role_id FROM sys_role WHERE role_key = %s", (role_key,))
        assert leftover is None, f"后置清理失败，测试角色残留: {role_key}"


@pytest.fixture(scope="function")
def cleanup_dicts(db: MySQLClient, rds: RedisClient):
    """字典测试级联清理夹具：同步清理 MySQL sys_dict_data / sys_dict_type 与 Redis sys_dict:* 缓存"""
    created_dict_types = []
    yield created_dict_types

    for dtype in created_dict_types:
        db.execute("DELETE FROM sys_dict_data WHERE dict_type = %s", (dtype,))
        db.execute("DELETE FROM sys_dict_type WHERE dict_type = %s", (dtype,))
        rds.delete(f"sys_dict:{dtype}")


FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost").rstrip("/")


@pytest.fixture(scope="function")
def authed_page_factory(request):
    """
    通用多角色鉴权浏览器工厂（支持任意角色 JWT 注入 + 失败自动截屏 & Trace Viewer 录屏回放）：
    用法：page = authed_page_factory(some_client.token)
    """
    from playwright.sync_api import sync_playwright

    opened = []
    p = sync_playwright().start()
    browser = p.chromium.launch(headless=True)

    def _make(token: str):
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        context.add_cookies(
            [
                {
                    "name": "Admin-Token",
                    "value": token,
                    "url": FRONTEND_URL,
                }
            ]
        )
        page = context.new_page()
        page.set_default_timeout(15000)
        opened.append((context, page))
        return page

    yield _make

    for context, page in opened:
        _attach_ui_failure_artifacts(request, context, page)
        context.close()
    browser.close()
    p.stop()


@pytest.fixture(scope="function")
def admin_page(admin_client: RuoyiClient, authed_page_factory):
    """
    UI + API 混合提速核心夹具（复用 authed_page_factory，自带失败 Trace 录屏回放）：
    直接注入超管 JWT Cookie（Admin-Token），跳过登录页面与图形验证码直达业务页！
    """
    return authed_page_factory(admin_client.token)

