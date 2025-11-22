from importlib.resources._legacy import deprecated

class RedisClient:
    def __init__(self, redis_client):
        self.redis_client = redis_client

    @deprecated
    def save_refresh_redis(self,token: str, user_id: str, expires: int = 6048000):
        try:
            self.redis_client.setex(token, expires, user_id)
        except Exception as e:
            raise Exception(f"Redis 저장 실패: {str(e)}")

    def get_refresh_redis(self, token: str) -> str:
        return self.redis_client.get(token)

    def delete_refresh_redis(self, token: str):
        return self.redis_client.delete(token)

    def get_redis_data(self, key):
        return self.redis_client.get(key)

    def save_redis_data(self, key, value, exp: int):
        try:
            self.redis_client.setex(key, exp, value)
        except Exception as e:
            raise Exception(f"error가 발생했습니다. error 내용 : {str(e)}")

    def check_redis_data(self,token:str) -> bool:
        return bool(self.redis_client.exists(token))