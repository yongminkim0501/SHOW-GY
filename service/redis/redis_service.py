import redis

from typing_extensions import deprecated

from service.redis.redis_singleton import Singleton
from core.config import settings

class RedisClient(metaclass=Singleton):
    def __init__(self):
        self.pool = redis.ConnectionPool(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
            db=settings.REDIS_DB,
            ssl=settings.REDIS_SSL if hasattr(settings, 'REDIS_SSL') else False,  # SSL 설정이 있다면
            decode_responses=True
        )
        self.client = redis.Redis(connection_pool=self.pool)

    def delete_redis_data(self, key: str):
        return self.client.delete(key)

    @deprecated
    def get_redis_data(self, key):
        return self.client.get(key)

    def save_redis_data(self, key, value, exp: int):
        try:
            self.client.setex(key, exp, value)
        except Exception as e:
            raise Exception(f"error가 발생했습니다. error 내용 : {str(e)}")

    def check_redis_data(self, key:str) -> bool:
        return bool(self.client.exists(key))

    def hget_redis_data(self, key:str, data:str):
        return self.client.hset(key, data)

    def hset_structed_redis_data(self, key:str, struct, data):
        return self.client.hset(key, struct, data)
