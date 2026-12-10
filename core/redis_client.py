import os
from typing import Optional
import redis


class RedisClient:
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
