import random
import uuid

from core.exceptions import RedisCodeIsDone


class MailCRUD:
    def __init__(self, redis):
        self.redis = redis

    async def match_email(self, email: str, code: int):
        key = f"verify:{email}"
        stored_data = await self.redis.get_redis_data(key)

        if not stored_data:
            raise RedisCodeIsDone()

        # Redis 데이터 타입 처리 (bytes -> str)
        if isinstance(stored_data, bytes):
            stored_code = stored_data.decode('utf-8')
        else:
            stored_code = str(stored_data)

        if int(stored_code) == code:
            await self.redis.delete_redis_data(key)
            return True
        return False

    async def send_verification_nm(self,email: str):
        verify_nm = random.randint(1000, 9999)
        await self.redis.save_redis_data(f"verify:{email}", verify_nm, exp=300)
        return verify_nm

    async def create_reset_token(self, email: str) -> str:
        token = uuid.uuid4().hex
        await self.redis.save_redis_data(f"reset_token:{token}", email, exp=600)
        return token

    async def verify_reset_token(self, token: str) -> str | None:
        key = f"reset_token:{token}"
        email = await self.redis.get_redis_data(key)
        if email:
            await self.redis.delete_redis_data(key)
            if isinstance(email, bytes):
                return email.decode('utf-8')
            return str(email)
        return None



