import random

from fastapi import HTTPException

class MailCRUD:
    def __init__(self, redis):
        self.redis = redis

    def match_email(self, email: str, code: int):
        try:
            key = f"verify:{email}"
            stored_data = self.redis.get_redis_data(key)
            if not stored_data:
                raise HTTPException(status_code=404, detail="인증번호가 만료되었거나 존재하지 않습니다.")

            stored_code = stored_data.decode('utf-8') if isinstance(stored_data, bytes) else str(stored_data)

            print(f"redis에 저장된 데이터: {stored_code}")
            print(f"입력된 데이터: {code}")

            if int(stored_code) == code:
                self.redis.delete_redis_data(key)  # 인증 성공 시 삭제
                return True
            return False

        except Exception as e:
            raise HTTPException(status_code=404, detail="만료되었습니다.")

    def send_verification_nm(self,email: str):
        verify_nm = random.randint(1000, 9999)
        self.redis.save_redis_data(email, verify_nm, exp=300)
        return verify_nm



