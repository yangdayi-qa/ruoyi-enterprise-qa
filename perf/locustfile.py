from locust import HttpUser, between, task
from core.redis_client import RedisClient


class RuoyiPerfUser(HttpUser):
    """
    RuoYi-Vue 真实全栈压测用户模型（SpringBoot + MySQL 8 + Redis 7）：
    - on_start: 每个虚拟用户上线先走真实验证码 + Redis 读码登录（含 BCrypt 计算）
    - 业务混合权重 5 : 3 : 1（字典 Redis 缓存查询 : MySQL 分页查用户 : JWT 鉴权查信息）
    """

    wait_time = between(0.2, 0.8)

    def on_start(self):
        # 屏蔽宿主机代理，避免访问本地 127.0.0.1:8080 走偏报错
        self.client.trust_env = False
        self.headers = {}

        cap_resp = self.client.get("/captchaImage", name="GET /captchaImage")
        uuid = cap_resp.json()["uuid"]
        code = RedisClient().get_captcha_code(uuid)

        with self.client.post(
            "/login",
            json={
                "username": "admin",
                "password": "admin123",
                "code": code,
                "uuid": uuid,
            },
            name="POST /login",
            catch_response=True,
        ) as resp:
            body = resp.json()
            if body.get("code") == 200 and "token" in body:
                self.headers = {"Authorization": f"Bearer {body['token']}"}
                resp.success()
            else:
                resp.failure(f"登录业务失败: {body}")

    @task(5)
    def query_dict_redis_cache(self):
        """高频场景（权重 5）：查字典接口（命中 Redis 缓存）"""
        # TODO 1: 使用 with self.client.get("/system/dict/data/type/sys_normal_disable", headers=self.headers, name="GET /system/dict/data/type", catch_response=True) as resp:
        #         判断 resp.json().get("code") == 200 则 resp.success()，否则 resp.failure(f"字典查询失败: {resp.text}")
        with self.client.get(
            "/system/dict/data/type/sys_normal_disable",
            headers=self.headers,
            name="GET /system/dict/data/type",
            catch_response=True,
        ) as resp:
            if resp.json().get("code") == 200:
                resp.success()
            else:
                resp.failure(f"字典查询失败：{resp.text}")

    @task(3)
    def query_user_list_mysql(self):
        """中频场景（权重 3）：分页查用户列表（命中 MySQL sys_user JOIN sys_dept）"""
        # TODO 2: 参考 TODO 1，请求 "/system/user/list?pageNum=1&pageSize=10"
        #         name 设为 "GET /system/user/list"，校验 resp.json().get("code") == 200
        with self.client.get(
            "/system/user/list?pageNum=1&pageSize=10",
            headers=self.headers,
            name="GET /system/user/list",
            catch_response=True,
        ) as resp:
            if resp.json().get("code") == 200:
                resp.success()
            else:
                resp.failure(f"字典查询失败：{resp.text}")

    @task(1)
    def query_current_user_info(self):
        """低频场景（权重 1）：JWT 鉴权查当前用户信息"""
        # TODO 3: 参考 TODO 1，请求 "/getInfo"
        #         name 设为 "GET /getInfo"，校验 resp.json().get("code") == 200
        with self.client.get(
            "/getInfo",
            headers=self.headers,
            name="GET /getInfo",
            catch_response=True,
        ) as resp:
            if resp.json().get("code") == 200:
                resp.success()
            else:
                resp.failure(f"字典查询失败：{resp.text}")
