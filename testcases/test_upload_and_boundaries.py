"""ToB 文件上传安全专项（Multipart PNG 落库 + 恶意 .jsp Webshell 拦截）+ JSON 数据驱动边界矩阵"""

import base64
import json
import uuid
from pathlib import Path

import allure
import pytest

from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient
from utils.data_factory import build_user_payload

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "user_boundary_cases.json"
BOUNDARY_CASES = json.loads(DATA_FILE.read_text(encoding="utf-8"))

# 合法的 1x1 像素透明 PNG 二进制（不依赖外部图片文件，CI 任意环境可复现）
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


@pytest.mark.upload
@allure.feature("文件上传安全与参数校验矩阵")
@allure.story("Multipart 头像上传落库 + 恶意 .jsp 脚本后缀拦截")
def test_avatar_upload_png_and_block_malicious_jsp(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_users: list,
):
    """
    验证：
    1. 上传合法 PNG（files={"avatarfile": ...}）返回 code=200 与 imgUrl，且 MySQL sys_user.avatar 同步落库；
    2. 上传恶意 Webshell 后缀 evil_shell.jsp，必须被白名单拦截（禁止任意文件上传漏洞）！
    """
    username = f"qa_up_{uuid.uuid4().hex[:8]}"
    password = "Test@123456"
    cleanup_users.append(username)
    assert (
        admin_client.post(
            "/system/user",
            json={
                "userName": username,
                "nickName": "上传测试号",
                "password": password,
                "deptId": 105,
                "status": "0",
                "roleIds": [],
                "postIds": [],
            },
        ).json()["code"]
        == 200
    )

    user_client = RuoyiClient()
    user_client.login(username, password)

    # TODO 1: 完成正向 PNG 上传落库 + 恶意 .jsp 拦截双断言：
    #   (a) 上传合法 PNG：
    #       ok_body = user_client.post(
    #           "/system/user/profile/avatar",
    #           files={"avatarfile": ("qa_avatar.png", PNG_1X1, "image/png")},
    #       ).json()
    #       断言 ok_body["code"] == 200
    #       img_url = ok_body["imgUrl"]
    #       断言 img_url.startswith("/profile/avatar/")
    #   (b) 查 MySQL 验证头像路径落库：
    #       row = db.query_one("SELECT avatar FROM sys_user WHERE user_name = %s", (username,))
    #       断言 row is not None and row["avatar"] == img_url
    #   (c) 尝试上传恶意 .jsp 文件：
    #       bad_body = user_client.post(
    #           "/system/user/profile/avatar",
    #           files={"avatarfile": ("evil_shell.jsp", b"<% out.println(1); %>", "application/octet-stream")},
    #       ).json()
    #       断言 bad_body["code"] != 200 and "后缀[jsp]不正确" in bad_body["msg"]
    ok_body = user_client.post(
        "/system/user/profile/avatar",
        files={"avatarfile": ("qa_avator.png", PNG_1X1, "image/png")},
    ).json()
    assert ok_body["code"] == 200
    img_url = ok_body["imgUrl"]
    assert img_url.startswith("/profile/avatar/")

    row = db.query_one("SELECT avatar FROM sys_user WHERE user_name = %s", (username,))
    assert row is not None and row["avatar"] == img_url

    bad_body = user_client.post(
        "/system/user/profile/avatar",
        files={"avatarfile": ("evil_shell.jsp", b"<% out.println(1); %>", "application/octet-stream")},
    ).json()
    assert bad_body["code"] != 200 and "后缀[jsp]不正确" in bad_body["msg"]


@pytest.mark.boundary
@allure.feature("文件上传安全与参数校验矩阵")
@allure.story("JSON 数据驱动：Spring @Validated 字段边界值参数化校验")
@pytest.mark.parametrize("case", BOUNDARY_CASES, ids=[c["title"] for c in BOUNDARY_CASES])
def test_user_create_validation_boundaries(
    admin_client: RuoyiClient,
    case: dict,
):
    """数据驱动验证空账号、31 位超长账号、非法邮箱、12 位超长手机号全部被后端 @Validated 精准拦截"""
    payload = build_user_payload()
    payload.update(case["override"])

    # TODO 2: 调用 admin_client.post("/system/user", json=payload).json()
    #         断言 body["code"] != 200 且 case["expected_msg"] in body["msg"]
    body = admin_client.post("/system/user", json=payload).json()
    assert body["code"] != 200 and case["expected_msg"] in body["msg"]
