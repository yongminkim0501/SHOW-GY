import random

from service.redis import redis_service
from fastapi import HTTPException

class MailCRUD:
    def __init__(self, redis):
        self.redis = redis

    def match_email(self, email: str, code: int):
        try:
            stored_data = self.redis.get_redis_data(email)
            if int(stored_data) == code:
                return {
                    "success": True,
                    "detail": "일치합니다."
                }
            return {
                "success": False,
                "detail": "일치하지 않습니다."
            }

        except Exception as e:
            raise HTTPException(status_code=404, detail="만료되었습니다.")

    def send_verification_nm(self,email: str):
        verify_nm = random.randint(1000, 9999)
        self.redis.save_redis_data(email, verify_nm, exp=300)
        return verify_nm



