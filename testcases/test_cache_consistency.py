"""ToB 中间件一致性王牌专项：Redis 缓存与 MySQL 双写同步 + 绕过接口改库脏缓存复现与刷新恢复"""

import uuid

import allure
import pytest

from core.api_client import RuoyiClient
from core.mysql_client import MySQLClient
from core.redis_client import RedisClient

pytestmark = pytest.mark.cache


def _create_dict_fixture(
    admin_client: RuoyiClient,
    cleanup_dicts: list,
    initial_label: str = "v1_initial",
):
    """公共造数：新建独立字典类型与 1 条字典数据，返回 (dict_type, dict_code, cache_key)"""
    dtype = f"qa_cache_{uuid.uuid4().hex[:8]}"
    cache_key = f"sys_dict:{dtype}"
    cleanup_dicts.append(dtype)

    assert (
        admin_client.post(
            "/system/dict/type",
            json={"dictName": f"缓存测试_{dtype}", "dictType": dtype, "status": "0"},
        ).json()["code"]
        == 200
    )
    assert (
        admin_client.post(
            "/system/dict/data",
            json={
                "dictType": dtype,
                "dictLabel": initial_label,
                "dictValue": "1",
                "dictSort": 1,
                "status": "0",
            },
        ).json()["code"]
        == 200
    )

    api_resp = admin_client.get(f"/system/dict/data/type/{dtype}").json()
    assert api_resp["code"] == 200 and len(api_resp["data"]) == 1
    dict_code = api_resp["data"][0]["dictCode"]
    return dtype, dict_code, cache_key


@allure.feature("Redis + MySQL 双写缓存一致性")
@allure.story("接口修改字典后，MySQL 与 Redis 缓存同步更新（防脏读）")
def test_dict_api_update_syncs_mysql_and_redis_cache(
    admin_client: RuoyiClient,
    db: MySQLClient,
    rds: RedisClient,
    cleanup_dicts: list,
):
    """验证：通过 PUT /system/dict/data 修改字典标签后，MySQL 与 Redis sys_dict:* 缓存必须同时变为新值"""
    dtype, dict_code, cache_key = _create_dict_fixture(admin_client, cleanup_dicts, "v1_initial")
    assert "v1_initial" in (rds.get(cache_key) or "")

    # TODO 1: 完成 API 修改 + MySQL & Redis 双层一致性断言：
    #   (a) 调用 admin_client.put("/system/dict/data", json={
    #           "dictCode": dict_code, "dictType": dtype,
    #           "dictLabel": "v2_api_updated", "dictValue": "1", "dictSort": 1, "status": "0",
    #       })，断言返回的 body["code"] == 200
    #   (b) 查 MySQL：row = db.query_one("SELECT dict_label FROM sys_dict_data WHERE dict_code = %s", (dict_code,))
    #       断言 row is not None and row["dict_label"] == "v2_api_updated"
    #   (c) 查 Redis 缓存：cached = rds.get(cache_key) or ""
    #       断言 "v2_api_updated" in cached and "v1_initial" not in cached
    resp = admin_client.put("/system/dict/data",json={
        "dictCode": dict_code, "dictType": dtype,
        "dictLabel": "v2_api_updated", "dictValue": "1", "dictSort": 1, "status": "0",
    })
    body =  resp.json()
    assert body["code"] == 200

    row = db.query_one("SELECT dict_label FROM sys_dict_data WHERE dict_code = %s",(dict_code,))
    assert row is not None and row["dict_label"] == "v2_api_updated"

    cached = rds.get(cache_key) or ""
    assert "v2_api_updated" in cached and "v1_initial" not in cached


@allure.feature("Redis + MySQL 双写缓存一致性")
@allure.story("直连 MySQL 热修产生脏缓存 → 调 refreshCache 恢复一致")
def test_direct_db_hotfix_stale_cache_and_refresh_recovery(
    admin_client: RuoyiClient,
    db: MySQLClient,
    rds: RedisClient,
    cleanup_dicts: list,
):
    """
    真实生产经典事故模拟（DBA 绕过后端直连 MySQL 改数据导致 Redis 缓存滞后）：
    1. 直接 UPDATE MySQL 把 dict_label 改成 'v3_db_hotfix'
    2. 调查询接口确认此时确实命中旧 Redis 缓存（仍返回 'v1_initial'）
    3. 调 DELETE /system/dict/type/refreshCache 刷新缓存
    4. 断言接口与 Redis 立刻同步为最新 MySQL 数据 'v3_db_hotfix'！
    """
    dtype, dict_code, cache_key = _create_dict_fixture(admin_client, cleanup_dicts, "v1_initial")

    # 模拟 DBA 绕过 Java 服务直连 MySQL 改库
    db.execute(
        "UPDATE sys_dict_data SET dict_label = %s WHERE dict_code = %s",
        ("v3_db_hotfix", dict_code),
    )

    # TODO 2: 完成脏缓存复现 + 刷新恢复 3 步断言：
    #   (a) 刷新前查接口：stale = admin_client.get(f"/system/dict/data/type/{dtype}").json()
    #       断言 stale["data"][0]["dictLabel"] == "v1_initial"（证实此时接口确实被旧 Redis 缓存命中！）
    #   (b) 调用缓存刷新接口：ref = admin_client.delete("/system/dict/type/refreshCache").json()
    #       断言 ref["code"] == 200
    #   (c) 刷新后再查接口与 Redis：
    #       fresh = admin_client.get(f"/system/dict/data/type/{dtype}").json()
    #       断言 fresh["data"][0]["dictLabel"] == "v3_db_hotfix"
    #       断言 "v3_db_hotfix" in (rds.get(cache_key) or "")
    stale = admin_client.get(f"/system/dict/data/type/{dtype}").json()
    assert stale["data"][0]["dictLabel"] == "v1_initial"

    ref = admin_client.delete("/system/dict/type/refreshCache").json()
    assert ref["code"] == 200

    fresh = admin_client.get(f"/system/dict/data/type/{dtype}").json()
    assert fresh["data"][0]["dictLabel"] == "v3_db_hotfix"
    assert "v3_db_hotfix" in (rds.get(cache_key) or "")
