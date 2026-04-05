from core.exceptions import RedisStoreFail, RedisFailGetData, RedisTokenDeleteFail

class RedisClient:
    def __init__(self, redis_client):
        self.redis_client = redis_client

    async def setup_redis_notifications(self):
        await self.redis_client.config_set("notify-keyspace-events", "Ex")

    async def save_data(self, data, key, expires: int = 6048000):
        try:
            await self.redis_client.setex(data, expires, key)
        except Exception:
            raise

    async def save_refresh_redis(self, token: str, user_id: str, expires: int = 6048000):
        try:
            await self.redis_client.setex(token, expires, user_id)
        except Exception as e:
            raise RedisStoreFail(detail=str(e))

    async def right_push(self, key, data):
        try:
            await self.redis_client.rpush(key, data)
        except Exception:
            raise

    async def get_refresh_redis(self, token: str) -> str:
        try:
            # Redis에서 가져온 값은 bytes일 수 있으므로 필요시 디코딩
            value = await self.redis_client.get(token)
            return value
        except Exception as e:
            raise RedisFailGetData(detail=str(e))

    async def delete_refresh_redis(self, token: str):
        try:
            return await self.redis_client.delete(token)
        except Exception as e:
            raise RedisTokenDeleteFail(detail=str(e))

    async def get_redis_data(self, key):
        try:
            return await self.redis_client.get(key)
        except Exception as e:
            raise RedisFailGetData(detail=str(e))

    async def get_list_data(self, key):
        """rpush로 저장된 리스트를 lrange로 전체 조회"""
        try:
            return await self.redis_client.lrange(key, 0, -1)
        except Exception as e:
            raise RedisFailGetData(detail=str(e))

    async def save_redis_data(self, key, value, exp: int):
        try:
            await self.redis_client.setex(key, exp, value)
        except Exception as e:
            raise RedisStoreFail(detail=str(e))

    async def check_redis_data(self, token: str) -> bool:
        return bool(await self.redis_client.exists(token))

    async def delete_redis_data(self, key: str):
        try:
            return await self.redis_client.delete(key)
        except Exception as e:
            raise RedisTokenDeleteFail(detail=str(e))