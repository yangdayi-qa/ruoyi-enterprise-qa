import os

import pytest
from playwright.sync_api import Page, expect
from core.api_client import RuoyiClient
from utils.data_factory import build_user_payload

pytestmark = pytest.mark.ui

USER_PAGE_URL = f"{os.getenv('FRONTEND_URL', 'http://localhost').rstrip('/')}/system/user"


def test_ui_bypass_login_via_cookie_injection(admin_page: Page):
    """混合提速 1：Cookie 注入 Admin-Token，跳过登录页与验证码直达「用户管理」页面"""
    # TODO 1: 调用 admin_page.goto(USER_PAGE_URL) 直接打开用户管理页
    # TODO 2: 用 expect(admin_page.get_by_placeholder("请输入用户名称")).to_be_visible()
    #         断言页面成功进入业务页（未被踢回 /login 登录页）
    # TODO 3: 用 expect(admin_page.locator(".el-table__body").get_by_text("admin", exact=True)).to_be_visible()
    #         断言表格中已渲染出默认超管 admin
    admin_page.goto(USER_PAGE_URL)
    expect(admin_page.get_by_placeholder("请输入用户名称")).to_be_visible()
    expect(
        admin_page.locator(".el-table__body").get_by_text("admin", exact=True)
    ).to_be_visible()


def test_api_create_then_ui_search_user(
    admin_client: RuoyiClient,
    admin_page: Page,
    cleanup_users: list,
):
    """混合提速 2（API 极速造数 + UI 搜索断言 + yield 清理）：前后端全链路闭环"""
    payload = build_user_payload()
    username = payload["userName"]
    cleanup_users.append(username)

    # TODO 1: 先用 API 极速造数：admin_client.post("/system/user", json=payload)，断言 code == 200
    # TODO 2: 打开用户管理页：admin_page.goto(USER_PAGE_URL)
    # TODO 3: 在搜索框输入新用户名：admin_page.get_by_placeholder("请输入用户名称").fill(username)
    # TODO 4: 点击搜索按钮：admin_page.get_by_role("button", name="搜索").click()
    # TODO 5: 用 expect(admin_page.locator(".el-table__body").get_by_text(username, exact=True)).to_be_visible()
    #         断言前端表格精准搜出并渲染了刚通过 API 创建的新用户
    resp = admin_client.post("/system/user",json=payload)
    assert resp.json()["code"] == 200
    admin_page.goto(USER_PAGE_URL)
    admin_page.get_by_placeholder("请输入用户名称").fill(username)
    admin_page.get_by_role("button",name="搜索").click()
    expect(admin_page.locator(".el-table__body").get_by_text(username,exact=True)).to_be_visible()
