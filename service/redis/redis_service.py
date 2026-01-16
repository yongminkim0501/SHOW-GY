from core.exceptions import RedisStoreFail, RedisFailGetData, RedisTokenDeleteFail


class RedisClient:
    def __init__(self, redis_client):
        self.redis_client = redis_client

    def save_refresh_redis(self,token: str, user_id: str, expires: int = 6048000):
        try:
            self.redis_client.setex(token, expires, user_id)
        except Exception as e:
            raise RedisStoreFail(detail = str(e))

    def get_refresh_redis(self, token: str) -> str:
        try:
            return self.redis_client.get(token)
        except Exception as e:
            raise RedisFailGetData(detail=str(e))

    def delete_refresh_redis(self, token: str):
        try:
            return self.redis_client.delete(token)
        except Exception as e:
            raise RedisTokenDeleteFail(detail=str(e))

    def get_redis_data(self, key):
        try:
            return self.redis_client.get(key)
        except Exception as e:
            raise RedisFailGetData(detail=str(e))

    def save_redis_data(self, key, value, exp: int):
        try:
            self.redis_client.setex(key, exp, value)
        except Exception as e:
            raise RedisStoreFail(detail=str(e))

    def check_redis_data(self,token:str) -> bool:
        return bool(self.redis_client.exists(token))

    def delete_redis_data(self, key: str):
        try:
            return self.redis_client.delete(key)
        except Exception as e:
            raise RedisTokenDeleteFail(detail=str(e))