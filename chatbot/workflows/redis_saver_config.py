from langgraph.checkpoint.memory import MemorySaver

from core.config import settings

# AsyncRedisSaver는 async ainvoke와 호환되는 비동기 checkpointer.
# 직접 인스턴스화는 동기지만 인덱스 생성(asetup)은 비동기라 main.py lifespan에서 한 번 호출한다.
# 패키지 부재나 연결 실패 시 안전하게 MemorySaver로 폴백 — 세션 영속성만 사라지고 동작은 유지.
try:
    from langgraph.checkpoint.redis.aio import AsyncRedisSaver
    checkpointer = AsyncRedisSaver(redis_url=settings.REDIS_URL)
except Exception:
    checkpointer = MemorySaver()
