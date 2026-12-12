import os
from typing import Optional

import redis


class RedisClient:
    """RuoYi Redis 助手：支持验证码直读、在线会话 Token 核验与防爆破风控计数断言"""

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        db: int = 0,
    ):
        resolved_host = host or os.getenv("REDIS_HOST", "127.0.0.1")
        resolved_port = int(port or os.getenv("REDIS_PORT", "6379"))
        self.client = redis.Redis(
            host=resolved_host, port=resolved_port, db=db, decode_responses=True
        )

    def get_captcha_code(self, uuid: str) -> str:
        key = f"captcha_codes:{uuid}"
        raw = self.client.get(key)
        if not raw:
            raise ValueError(f"Redis中未找到验证码: {key}")
        return raw.strip('"')

    def exists(self, key: str) -> bool:
        return bool(self.client.exists(key))

    def get(self, key: str) -> Optional[str]:
        return self.client.get(key)

    def delete(self, *keys: str) -> int:
        return int(self.client.delete(*keys))
