from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.redis import RedisSaver

from core.config import settings

try:
    checkpointer = RedisSaver(settings.REDIS_URL)
except Exception:
    # 로컬 개발이나 테스트 환경에서는 Redis가 없을 수 있으므로 메모리 세이버로 안전하게 폴백한다.
    checkpointer = MemorySaver()
