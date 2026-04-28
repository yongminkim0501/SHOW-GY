import redis.asyncio as redis  # 1. 비동기 라이브러리로 교체
from core.config import settings
from infra.redis.redis_error_check import handle_redis_connection_error

# Redis 연결/명령 대기 시 무한 대기 방지 (초 단위)
REDIS_CONNECT_TIMEOUT = 5
REDIS_SOCKET_TIMEOUT = 15


class RedisClient:
    def __init__(self):
        # 2. 비동기용 ConnectionPool 생성 (타임아웃으로 무한 대기 방지)
        self.pool = redis.ConnectionPool(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
            db=settings.REDIS_DB,
            decode_responses=True,
            socket_connect_timeout=REDIS_CONNECT_TIMEOUT,
            socket_timeout=REDIS_SOCKET_TIMEOUT,
        )
        # 3. 비동기 클라이언트 인스턴스 생성
        self.checkpoint_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            password=settings.REDIS_PASSWORD,
            db=settings.REDIS_DB,
            decode_responses=False,
            socket_connect_timeout=REDIS_CONNECT_TIMEOUT,
            socket_timeout=REDIS_SOCKET_TIMEOUT,
        )
        self.client = redis.Redis(connection_pool=self.pool)

    @handle_redis_connection_error
    async def get_redis_client(self): # 4. async def로 변경
        # 비동기 라이브러리에서는 ping 등으로 연결 확인 시 await가 필요할 수 있음
        return self.client

    @handle_redis_connection_error
    async def get_checkpoint_client(self): # 5. async def로 변경
        return self.checkpoint_client