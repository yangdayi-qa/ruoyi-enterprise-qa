"""ToB 银行/政企高频刚需：Excel 二进制导出内容校验 + Spring AOP 异步审计日志（sys_oper_log / sys_logininfor）轮询核验"""

import allure
import pytest

from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient
from utils.data_factory import build_user_payload
from utils.xlsx_parser import extract_xlsx_cells, poll_until

pytestmark = pytest.mark.audit


@allure.feature("文件导出与合规审计日志")
@allure.story("POST /system/user/export：校验 XLSX 魔数、响应头与导出单元格内容")
def test_export_users_excel_binary_and_content(
    admin_client: RuoyiClient,
    cleanup_users: list,
):
    """
    真实企业导出接口不能只断言 status_code == 200（很多时候后端报错塞了 JSON 或空表也是 200！）：
    必须校验 4 层：HTTP 200 + Excel Content-Type + ZIP/XLSX 魔数 PK\\x03\\x04 + 解析出真实表头与刚创建的用户行！
    """
    payload = build_user_payload()
    username = payload["userName"]
    cleanup_users.append(username)
    assert admin_client.post("/system/user", json=payload).json()["code"] == 200

    # 按新建用户名过滤导出，减小文件体积且精准验证条件导出
    resp = admin_client.post("/system/user/export", data={"userName": username})

    # TODO 1: 完成 4 层 Excel 导出校验：
    #   (a) 断言 resp.status_code == 200
    #   (b) 断言 "spreadsheetml.sheet" in resp.headers.get("Content-Type", "")
    #   (c) 断言 resp.content.startswith(b"PK\x03\x04")（验证是合法 XLSX 压缩包魔数，绝非 HTML/JSON 报错页）
    #   (d) 用 cells = extract_xlsx_cells(resp.content) 解析所有单元格文本
    #       断言 "登录名称" in cells and username in cells
    assert resp.status_code == 200
    assert "spreadsheetml.sheet" in resp.headers.get("Content-Type","")
    assert resp.content.startswith(b"PK\x03\x04")
    cells = extract_xlsx_cells(resp.content)
    assert "登录名称" in cells and username in cells

@allure.feature("文件导出与合规审计日志")
@allure.story("异步审计日志落库：智能轮询核验 sys_oper_log 与 sys_logininfor")
def test_async_audit_logs_recorded_in_mysql(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_users: list,
):
    """
    若依通过 Spring AOP @Log + AsyncManager 线程池异步写入操作日志与登录日志：
    不能硬写 time.sleep(3) 拖慢执行，使用 poll_until() 智能轮询直到落库即刻断言！
    """
    payload = build_user_payload()
    username = payload["userName"]
    cleanup_users.append(username)

    # 1. 触发操作日志（sys_oper_log）：管理员新增测试用户
    assert admin_client.post("/system/user", json=payload).json()["code"] == 200

    # 2. 触发登录日志（sys_logininfor）：新测试用户成功登录一次
    user_client = RuoyiClient()
    user_client.login(username, payload["password"])

    # TODO 2: 使用 poll_until() 轮询查库并断言 2 张审计日志表：
    #   (a) 轮询查操作日志 sys_oper_log：
    #       oper_row = poll_until(
    #           lambda: db.query_one(
    #               "SELECT title, oper_name, oper_url, status FROM sys_oper_log "
    #               "WHERE oper_url = '/system/user' AND oper_param LIKE %s ORDER BY oper_id DESC LIMIT 1",
    #               (f"%{username}%",),
    #           )
    #       )
    #       断言 oper_row is not None and oper_row["oper_name"] == "admin" and oper_row["status"] == 0
    #   (b) 轮询查登录日志 sys_logininfor：
    #       login_row = poll_until(
    #           lambda: db.query_one(
    #               "SELECT user_name, status, msg FROM sys_logininfor "
    #               "WHERE user_name = %s ORDER BY info_id DESC LIMIT 1",
    #               (username,),
    #           )
    #       )
    #       断言 login_row is not None and login_row["status"] == "0" and "登录成功" in login_row["msg"]
    oper_row = poll_until(
        lambda: db.query_one(
            "SELECT title, oper_name, oper_url, status FROM sys_oper_log "
            "WHERE oper_url = '/system/user' AND oper_param LIKE %s ORDER BY oper_id DESC LIMIT 1",
            (f"%{username}%",),
        )
    )
    assert oper_row is not None and oper_row["oper_name"] == "admin" and oper_row["status"] == 0

    login_row = poll_until(
        lambda: db.query_one(
            "SELECT user_name, status, msg FROM sys_logininfor "
            "WHERE user_name = %s ORDER BY info_id DESC LIMIT 1",
            (username,),
        )
    )
    assert login_row is not None and login_row["status"] == "0" and "登录成功" in login_row["msg"]
