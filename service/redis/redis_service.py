from importlib.resources._legacy import deprecated

from service.redis.redis_dependency import redis_client

@deprecated
def save_refresh_redis(token: str, user_id: str, expires: int = 6048000):
    try:
        redis_client.setex(token, expires, user_id)
    except Exception as e:
        raise Exception(f"Redis 저장 실패: {str(e)}")

def get_refresh_redis(token: str) -> str:
    return redis_client.get(token)

def delete_refresh_redis(token: str):
    redis_client.delete(token)

def get_redis_data(key):
    return redis_client.get(key)

def save_redis_data(key, value, exp: int):
    try:
        redis_client.set(key, value, exp)
    except Exception as e:
        raise print(f"error가 발생했습니다. error 내용 : {str(e)}")

def check_redis_data(token:str) -> bool:
    return bool(redis_client.exists(token))