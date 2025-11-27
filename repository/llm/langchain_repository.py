from service.redis.redis_service import RedisClient


class LangChainRepository:
    def __init__(self, redis: RedisClient):
        self.redis = redis
