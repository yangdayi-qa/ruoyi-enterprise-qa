"""RuoYi-Vue3（Element Plus）用户管理页 Page Object Model"""

import os

from playwright.sync_api import Locator, Page

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost").rstrip("/")


class UserPage:
    """封装 /system/user 页面的定位器与 Element Plus 弹窗交互动作"""

    def __init__(self, page: Page):
        self.page = page

    def open(self) -> None:
        self.page.goto(f"{FRONTEND_URL}/system/user")

    @property
    def search_username_input(self) -> Locator:
        return self.page.locator(".tree-sidebar-content").get_by_placeholder("请输入用户名称")

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="新增")

    @property
    def export_button(self) -> Locator:
        return self.page.get_by_role("button", name="导出")

    @property
    def dialog(self) -> Locator:
        return self.page.locator(".el-dialog:visible")

    def table_cell(self, text: str) -> Locator:
        return self.page.locator(".el-table__body").get_by_text(text, exact=True)

    def search_user(self, username: str) -> None:
        self.search_username_input.fill(username)
        self.page.get_by_role("button", name="搜索").click()

    def create_user_via_dialog(self, username: str, nick_name: str, password: str) -> None:
        """点击「新增」打开 Element Plus 对话框，填写必填项并点击「确 定」提交"""
        self.add_button.click()
        dlg = self.dialog
        dlg.get_by_placeholder("请输入用户昵称").fill(nick_name)
        dlg.get_by_placeholder("请输入用户名称").fill(username)
        dlg.get_by_placeholder("请输入用户密码").fill(password)
        dlg.get_by_role("button", name="确 定").click()
