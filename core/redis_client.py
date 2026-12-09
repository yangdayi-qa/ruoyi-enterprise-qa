import redis


class RedisClient:
    def __init__(self, host="127.0.0.1", port=6379, db=0):
        self.client = redis.Redis(host=host, port=port, db=db, decode_responses=True)

    def get_captcha_code(self, uuid: str) -> str:
        key = f"captcha_codes:{uuid}"
        raw = self.client.get(key)
        if not raw:
            raise ValueError(f"Redis中未找到验证码: {key}")
        return raw.strip('"')
