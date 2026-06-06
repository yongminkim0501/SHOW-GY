import os

from langgraph.checkpoint.memory import MemorySaver

from core.config import settings

# AsyncRedisSaver는 async ainvoke와 호환되는 비동기 checkpointer.
# 직접 인스턴스화는 동기지만 인덱스 생성(asetup)은 비동기라 main.py lifespan에서 한 번 호출한다.
# 패키지 부재나 연결 실패 시 안전하게 MemorySaver로 폴백 — 세션 영속성만 사라지고 동작은 유지.
#
# 로컬(ENV != production)에서는 RediSearch 모듈을 갖춘 Redis Stack 이 없을 수 있어
# AsyncRedisSaver(asetup 시 FT.CREATE) 가 실패한다. 로컬은 세션 영속성이 불필요하므로
# 처음부터 MemorySaver 를 써서 챗봇 스트리밍이 Redis 없이도 동작하게 한다.
if os.getenv("ENV", "local") != "production":
    checkpointer = MemorySaver()
else:
    try:
        from langgraph.checkpoint.redis.aio import AsyncRedisSaver
        checkpointer = AsyncRedisSaver(redis_url=settings.REDIS_URL)
    except Exception:
        checkpointer = MemorySaver()
