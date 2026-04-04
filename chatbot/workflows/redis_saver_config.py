from langgraph.checkpoint.redis import RedisSaver

from infra.redis.redis_config import RedisClient
from core.config import settings

redis_service = RedisClient()
checkpoint_redis = redis_service.get_checkpoint_client()

checkpointer = RedisSaver(settings.REDIS_URL)