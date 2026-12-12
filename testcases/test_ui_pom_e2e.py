"""RuoYi-Vue3 前端 POM 端到端闭环：Element Plus 弹窗新增用户查库 + v-hasPermi 按钮级权限隐藏校验"""

import uuid

import allure
import pytest
from playwright.sync_api import Page, expect

from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient
from pages.user_page import UserPage

pytestmark = pytest.mark.ui


@allure.feature("RuoYi-Vue3 Playwright POM 混合端到端")
@allure.story("UI 弹窗新增用户 → 校验成功提示与 MySQL BCrypt 加密落库")
def test_ui_dialog_create_user_verified_in_mysql(
    admin_page: Page,
    db: MySQLClient,
    cleanup_users: list,
):
    """
    反向混合闭环（UI 操作 → MySQL 查库双断言）：
    1. 用 POM 在前端打开 /system/user，点击「新增」填写 Element Plus 弹窗表单并提交
    2. 校验前端弹出「新增成功」提示
    3. 直连 MySQL 校验新用户已真实落库且密码以 BCrypt ($2a$) 加密存储
    """
    suffix = uuid.uuid4().hex[:6]
    username = f"ui_qa_{suffix}"  # 注意前端表单校验 userName 长度 2~20 位
    nick_name = f"前端弹窗号_{suffix}"
    password = "Test@123456"
    cleanup_users.append(username)

    user_page = UserPage(admin_page)
    user_page.open()
    user_page.create_user_via_dialog(username=username, nick_name=nick_name, password=password)

    # TODO 1: 完成前端提示 + MySQL 落库双断言：
    #   (a) 断言前端提示出现：expect(admin_page.get_by_text("新增成功")).to_be_visible()
    #   (b) 查 MySQL 确认落库且密码加密：
    #       row = db.query_one("SELECT user_name, nick_name, password FROM sys_user WHERE user_name = %s", (username,))
    #       assert row is not None
    #       assert row["nick_name"] == nick_name
    #       assert row["password"].startswith("$2a$")
    expect(admin_page.get_by_text("新增成功")).to_be_visible()
    row = db.query_one("SELECT user_name, nick_name, password FROM sys_user WHERE user_name = %s", (username,))
    assert row is not None
    assert row["nick_name"] == nick_name
    assert row["password"].startswith("$2a$")


@allure.feature("RuoYi-Vue3 Playwright POM 混合端到端")
@allure.story("前端按钮级 RBAC（v-hasPermi）：只读角色进入页面必须隐藏新增与导出按钮")
def test_ui_v_has_permi_hides_add_and_export_for_readonly_role(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_roles: list,
    cleanup_users: list,
    authed_page_factory,
):
    """
    真·前后端联动权限测试（面试王炸！）：
    1. API 极速造数：创建只读角色（menuIds=[100, 1000]，不含新增 1001 与导出 1004），设 dataScope='5' 仅本人
    2. API 创建用户绑定该角色并登录拿到 JWT
    3. 通过 authed_page_factory(ro_client.token) 注入该只读角色的 Cookie 打开 /system/user
    4. 断言：页面列表正常展示本人账号，但受 v-hasPermi 控制的「新增」「导出」按钮必须隐藏！
    """
    suffix = uuid.uuid4().hex[:6]
    role_key = f"ui_ro_{suffix}"
    username = f"ui_ro_{suffix}"
    password = "Test@123456"
    cleanup_roles.append(role_key)
    cleanup_users.append(username)

    assert (
        admin_client.post(
            "/system/role",
            json={
                "roleName": f"前端只读_{suffix}",
                "roleKey": role_key,
                "roleSort": 99,
                "status": "0",
                "menuIds": [1, 100, 1000],  # 1=系统管理父目录（Vue动态路由必须带父节点才能挂载 /system/user）
                "deptIds": [],
                "menuCheckStrictly": True,
                "deptCheckStrictly": True,
            },
        ).json()["code"]
        == 200
    )
    role_row = db.query_one("SELECT role_id FROM sys_role WHERE role_key = %s", (role_key,))
    assert role_row is not None
    role_id = role_row["role_id"]

    assert (
        admin_client.put(
            "/system/role/dataScope",
            json={
                "roleId": role_id,
                "roleName": f"前端只读_{suffix}",
                "roleKey": role_key,
                "roleSort": 99,
                "dataScope": "5",
                "deptIds": [],
                "deptCheckStrictly": True,
            },
        ).json()["code"]
        == 200
    )
    assert (
        admin_client.post(
            "/system/user",
            json={
                "userName": username,
                "nickName": "前端只读号",
                "password": password,
                "deptId": 105,
                "status": "0",
                "roleIds": [role_id],
                "postIds": [],
            },
        ).json()["code"]
        == 200
    )

    ro_client = RuoyiClient()
    ro_client.login(username, password)

    ro_page = authed_page_factory(ro_client.token)
    user_page = UserPage(ro_page)
    user_page.open()

    # TODO 2: 完成前端按钮级权限显隐断言（v-hasPermi）：
    #   (a) 确认页面正常进入且表格渲染了本人账号：
    #       expect(user_page.table_cell(username)).to_be_visible()
    #   (b) 确认受 v-hasPermi="['system:user:add']" / "['system:user:export']" 控制的按钮被前端隐藏：
    #       expect(user_page.add_button).to_be_hidden()
    #       expect(user_page.export_button).to_be_hidden()
    expect(user_page.table_cell(username)).to_be_visible()
    expect(user_page.add_button).to_be_hidden()
    expect(user_page.export_button).to_be_hidden()
