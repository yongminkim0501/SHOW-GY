from fastapi import Depends
from redis import Redis

from service.redis.redis_service import RedisClient
from service.redis.redis_dependency import redis_client

def get_redis()->redis_client:
    return redis_client

def get_redis_client(redis_client:Redis = Depends(get_redis))->RedisClient:
    return RedisClient(redis_client=redis_client)