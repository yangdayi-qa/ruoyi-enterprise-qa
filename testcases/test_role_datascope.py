"""ToB 企业级核心专项：动态角色授权 + MySQL 3 表关联核验 + DataScope 行级数据权限 + 停用角色即时失效"""

import uuid

import allure
import pytest

from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient

pytestmark = [pytest.mark.rbac, pytest.mark.datascope]

# RuoYi sys_menu 中“用户管理”模块的核心菜单权限 ID：
# 100 = system:user:list（列表查看），1000 = system:user:query（详情查询）
# 注意：故意不给 1001（system:user:add 新增用户权限）
USER_READONLY_MENUS = [100, 1000]


def _create_readonly_role_and_user(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_roles: list,
    cleanup_users: list,
    data_scope: str = "5",
):
    """
    公共前置造数：
    1. 动态创建一个只读角色（绑定 menuIds=[100, 1000]）
    2. 设置该角色的数据权限（默认 dataScope="5" = 仅本人数据权限）
    3. 动态创建一个测试用户并绑定该角色
    返回：(role_id, role_key, user_id, username, password)
    """
    suffix = uuid.uuid4().hex[:8]
    role_key = f"qa_readonly_{suffix}"
    username = f"qa_ds_{suffix}"
    password = "Test@123456"

    cleanup_roles.append(role_key)
    cleanup_users.append(username)

    role_resp = admin_client.post(
        "/system/role",
        json={
            "roleName": f"只读角色_{suffix}",
            "roleKey": role_key,
            "roleSort": 99,
            "status": "0",
            "menuIds": USER_READONLY_MENUS,
            "deptIds": [],
            "menuCheckStrictly": True,
            "deptCheckStrictly": True,
        },
    )
    assert role_resp.json().get("code") == 200, f"创建角色失败: {role_resp.text}"

    role_row = db.query_one("SELECT role_id FROM sys_role WHERE role_key = %s", (role_key,))
    assert role_row is not None
    role_id = role_row["role_id"]

    ds_resp = admin_client.put(
        "/system/role/dataScope",
        json={
            "roleId": role_id,
            "roleName": f"只读角色_{suffix}",
            "roleKey": role_key,
            "roleSort": 99,
            "dataScope": data_scope,
            "deptIds": [],
            "deptCheckStrictly": True,
        },
    )
    assert ds_resp.json().get("code") == 200, f"设置 DataScope 失败: {ds_resp.text}"

    user_resp = admin_client.post(
        "/system/user",
        json={
            "userName": username,
            "nickName": f"数据权限号_{suffix}",
            "password": password,
            "deptId": 105,
            "status": "0",
            "roleIds": [role_id],
            "postIds": [],
        },
    )
    assert user_resp.json().get("code") == 200, f"创建用户失败: {user_resp.text}"

    user_row = db.query_one("SELECT user_id FROM sys_user WHERE user_name = %s", (username,))
    assert user_row is not None
    return role_id, role_key, user_row["user_id"], username, password


@allure.feature("ToB 权限中心：动态角色与 DataScope")
@allure.story("MySQL 3 表关联核验 + 仅本人行级隔离 + 按钮级越权拦截")
def test_dynamic_role_menu_and_datascope_isolation(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_roles: list,
    cleanup_users: list,
):
    """
    验证：
    1. MySQL 关联表 sys_role_menu 精确落库 2 条菜单权限，sys_user_role 精确绑定该角色；
    2. 该账号登录查 /system/user/list 时，因 dataScope='5'（仅本人）只能看到自己 1 条记录，绝不泄露 admin/ry；
    3. 该账号尝试调 POST /system/user（需要 1001 新增权限）必须被拦截返回 403！
    """
    role_id, _role_key, user_id, username, password = _create_readonly_role_and_user(
        admin_client, db, cleanup_roles, cleanup_users, data_scope="5"
    )

    # TODO 1: 完成以下 3 步断言（数据库关联 + 行级隔离 + 按钮级防越权）：
    #   (a) 查 sys_role_menu 条数：
    #       menu_cnt = db.query_one("SELECT COUNT(*) AS cnt FROM sys_role_menu WHERE role_id = %s", (role_id,))
    #       断言 menu_cnt["cnt"] == 2
    #   (b) 查 sys_user_role 绑定关系：
    #       bind_row = db.query_one("SELECT role_id FROM sys_user_role WHERE user_id = %s", (user_id,))
    #       断言 bind_row is not None and bind_row["role_id"] == role_id
    #   (c) 用新账号登录（client = RuoyiClient(); client.login(username, password)）：
    #       - 调 list_body = client.get("/system/user/list").json()
    #         断言 list_body["code"] == 200
    #         取出用户名列表 names = [row["userName"] for row in list_body["rows"]]
    #         断言 names == [username]（证明行级 DataScope=5 生效，看不到 admin/ry！）
    #       - 调 add_body = client.post("/system/user", json={"userName": "no_perm_add", "nickName": "x", "password": password}).json()
    #         断言 add_body["code"] == 403（证明按钮级菜单权限拦截生效！）
    menu_cnt = db.query_one("SELECT COUNT(*) AS cnt FROM sys_role_menu WHERE role_id = %s",(role_id,))
    assert menu_cnt["cnt"] == 2
    bind_row = db.query_one("SELECT role_id FROM sys_user_role WHERE user_id = %s",(user_id,))
    assert bind_row is not None and bind_row["role_id"] == role_id

    client = RuoyiClient()
    client.login(username,password)
    list_body = client.get("/system/user/list").json()
    assert list_body["code"] == 200
    names = [row["userName"] for row in list_body["rows"]]
    assert names == [username]
    add_body = client.post("/system/user",json={"userName": "no_perm_add", "nickName": "x", "password": password}).json()
    assert add_body["code"] == 403


@allure.feature("ToB 权限中心：动态角色与 DataScope")
@allure.story("停用角色后用户菜单权限即时失效")
def test_disable_role_revokes_permission_immediately(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_roles: list,
    cleanup_users: list,
):
    """
    验证：角色停用（status='1'）后，绑定该角色的用户重新登录调 /system/user/list 必须从 200 立刻变为 403！
    """
    role_id, _role_key, _user_id, username, password = _create_readonly_role_and_user(
        admin_client, db, cleanup_roles, cleanup_users, data_scope="5"
    )

    # 停用前：确认当前确实有权限查看用户列表（返回 200）
    before_client = RuoyiClient()
    before_client.login(username, password)
    assert before_client.get("/system/user/list").json()["code"] == 200

    # TODO 2: 完成以下 3 步：
    #   (a) 管理员停用该角色：
    #       dis_resp = admin_client.put("/system/role/changeStatus", json={"roleId": role_id, "status": "1"})
    #       断言 dis_resp.json()["code"] == 200
    #   (b) 查库确认 sys_role.status 真的变成了 "1"：
    #       role_status = db.query_one("SELECT status FROM sys_role WHERE role_id = %s", (role_id,))
    #       断言 role_status is not None and role_status["status"] == "1"
    #   (c) 用新客户端重新登录（after_client = RuoyiClient(); after_client.login(username, password)）：
    #       调 after_body = after_client.get("/system/user/list").json()
    #       断言 after_body["code"] == 403 and "没有权限" in after_body["msg"]
    dis_resp = admin_client.put("/system/role/changeStatus",json={"roleId": role_id, "status": "1"})
    assert dis_resp.json()["code"] == 200
    role_status = db.query_one("SELECT status FROM sys_role WHERE role_id = %s",(role_id,))
    assert role_status is not None and role_status["status"] == "1"
    after_client = RuoyiClient()
    after_client.login(username,password)
    after_body = after_client.get("/system/user/list").json()
    assert after_body["code"] == 403 and "没有权限" in after_body["msg"]
