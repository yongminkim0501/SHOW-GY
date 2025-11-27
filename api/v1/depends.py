from fastapi import Depends
from redis import Redis
from sqlalchemy.orm import Session
from service.redis.redis_dependency import redis_client
from service.redis.redis_service import RedisClient
from database.local_develop_session import get_db

def get_redis()->redis_client:
    return redis_client

def get_redis_client(redis_client:Redis = Depends(get_redis))->RedisClient:
    return RedisClient(redis_client=redis_client)
