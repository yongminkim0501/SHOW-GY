import redis

from core.config import settings
from infra.redis.redis_error_check import handle_redis_connection_error

class RedisClient:
    def __init__(self):
        self.pool = redis.ConnectionPool(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
            db=settings.REDIS_DB,
            #ssl=settings.REDIS_SSL if hasattr(settings, 'REDIS_SSL') else False,  # SSL 설정이 있다면
            decode_responses=True
        )
        self.client = redis.Redis(connection_pool=self.pool)

    @handle_redis_connection_error
    def get_redis_client(self):
        return self.client