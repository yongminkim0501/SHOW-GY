class RedisClient:
    def __init__(self, redis_client):
        self.redis_client = redis_client

    def delete_refresh_redis(self, token: str):
        return self.redis_client.delete(token)

    def get_redis_data(self, key):
        return self.redis_client.get(key)

    def save_redis_data(self, key, value, exp: int):
        try:
            self.redis_client.setex(key, exp, value)
        except Exception as e:
            raise Exception(f"error가 발생했습니다. error 내용 : {str(e)}")

    def check_redis_data(self,token:str) -> bool:
        return bool(self.redis_client.exists(token))