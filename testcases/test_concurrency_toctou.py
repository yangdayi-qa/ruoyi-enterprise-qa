"""ToB 高并发安全专项：使用 threading.Barrier(5) 复现并固化 RuoYi-Vue 真实 TOCTOU 并发重名漏洞"""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import allure
import pytest

from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient

pytestmark = pytest.mark.concurrency


@allure.feature("高并发竞态与数据库唯一性治理")
@allure.story("TOCTOU 真 Bug 回归：5 路并发创建同名账号导致 MySQL 写入多条重名记录")
@pytest.mark.xfail(
    reason="真实服务端缺陷 RUOYI-BUG-001：sys_user.user_name 缺失数据库 UNIQUE 索引，仅靠 Java 代码层 checkUserNameUnique 先查后插，5 路同毫秒并发竟写入多条同名账号并导致登录 selectOne() 500 崩溃",
    raises=AssertionError,
    strict=True,
)
def test_concurrent_create_duplicate_username_toctou(
    admin_client: RuoyiClient,
    db: MySQLClient,
    cleanup_users: list,
):
    """
    真实 TOCTOU（Time-of-Check to Time-of-Use）竞态复现：
    5 条线程各自持有独立 RuoyiClient（避免共享非线程安全的 requests.Session），
    在 threading.Barrier(5) 对齐后同一毫秒并发 POST /system/user 创建同一 userName。
    安全系统必须仅允许 1 条成功、MySQL 中最多存在 1 条记录！
    """
    username = f"qa_toctou_{uuid.uuid4().hex[:8]}"
    cleanup_users.append(username)  # yield 后会按 user_name 全量物理清理 5 条重名脏数据！

    n = 5
    barrier = threading.Barrier(n)
    token = admin_client.token

    def worker() -> dict:
        client = RuoyiClient()
        client.session.headers.update({"Authorization": f"Bearer {token}"})
        barrier.wait()
        return client.post(
            "/system/user",
            json={
                "userName": username,
                "nickName": "并发重名探针",
                "password": "Test@123456",
                "deptId": 105,
                "status": "0",
                "roleIds": [],
                "postIds": [],
            },
        ).json()

    with ThreadPoolExecutor(max_workers=n) as pool:
        results = [f.result() for f in [pool.submit(worker) for _ in range(n)]]

    # TODO 1: 统计并发结果并做接口 + MySQL 双层断言（预期触发 XFAIL 捕获真 Bug！）：
    #   (a) 计算成功次数：ok_count = sum(1 for r in results if r.get("code") == 200)
    #   (b) 查 MySQL 中该同名账号的真实行数：
    #       row = db.query_one("SELECT COUNT(*) AS cnt FROM sys_user WHERE user_name = %s", (username,))
    #       db_cnt = row["cnt"]
    #   (c) 断言：
    #       assert ok_count == 1 and db_cnt == 1, f"TOCTOU 并发重名漏洞！5 路并发成功 {ok_count} 次，MySQL 落库 {db_cnt} 条同名记录"
    ok_count = sum(1 for r in results if r.get("code") == 200)
    row = db.query_one("SELECT COUNT(*) AS cnt FROM sys_user WHERE user_name = %s", (username,))
    assert row is not None
    db_cnt = row["cnt"]
    assert ok_count == 1 and db_cnt == 1, f"TOCTOU 并发重名漏洞！5路并发成功{ok_count}次，MySQL落库{db_cnt}条同名记录"
