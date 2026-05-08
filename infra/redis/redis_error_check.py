from redis.exceptions import ConnectionError
from functools import wraps

from core.exceptions import RedisRuntimeError

def handle_redis_connection_error(func):
    @wraps(func)
    async def wrapper(*args, **kwargs): # 1. async 선언
        try:
            # 2. 비동기 함수인 func를 await로 실행
            return await func(*args, **kwargs)
        except ConnectionError as e:
            print(f"❌ Redis 연결 오류 발생 - {func.__name__} 실패: {e}")
            raise ConnectionError(f"Redis 연결 실패로 {func.__name__} 실행 불가")
        except Exception as e:
            print(f"🔥 Redis 작업 중 진짜 에러 발생: {type(e).__name__} - {e}")
            raise RedisRuntimeError(detail=str(e))

    return wrapper