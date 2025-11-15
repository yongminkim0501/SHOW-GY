from service.redis.redis_dependency import redis_client

def save_refresh_redis(token: str, user_id: str, expires:int = 6048000):
    try:
        redis_client.setex(token, expires, user_id)
    except Exception as e:
        raise Exception(f"Redis 저장 실패: {str(e)}")

def get_refresh_redis(token: str) -> str:
    return redis_client.get(token)

def delete_refresh_redis(token: str):
    redis_client.delete(token)