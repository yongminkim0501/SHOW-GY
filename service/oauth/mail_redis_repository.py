import random

from fastapi import HTTPException

from core.exceptions import RedisCodeIsDone


class MailCRUD:
    def __init__(self, redis):
        self.redis = redis

    def match_email(self, email: str, code: int):
        key = f"verify:{email}"
        stored_data = self.redis.get_redis_data(key)

        if not stored_data:
            raise RedisCodeIsDone()

        stored_code = stored_data.decode('utf-8') if isinstance(stored_data, bytes) else str(stored_data)

        if int(stored_code) == code:
            self.redis.delete_redis_data(key)  # 인증 성공 시 삭제
            return True

        return False

    def send_verification_nm(self,email: str):
        verify_nm = random.randint(1000, 9999)
        self.redis.save_redis_data(email, verify_nm, exp=300)
        return verify_nm



