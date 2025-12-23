import redis

from core.config import settings
from infra.redis.redis_error_check import handle_redis_connection_error

class RedisClient:
    def __init__(self):
        self.pool = redis.ConnectionPool(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
            db=settings.REDIS_DB,
            ssl=settings.REDIS_SSL if hasattr(settings, 'REDIS_SSL') else False,  # SSL 설정이 있다면
            decode_responses=True
        )
        self.client = redis.Redis(connection_pool=self.pool)

    @handle_redis_connection_error
    def get_redis_client(self):
        return self.client

    @handle_redis_connection_error
    def delete_redis_data(self, key: str):
        return self.client.delete(key)

    @handle_redis_connection_error
    def get_redis_data(self, key):
        return self.client.get(key)

    @handle_redis_connection_error
    def save_redis_data(self, key, data, exp: int):
        self.client.setex(key, exp, data)

    @handle_redis_connection_error
    def check_redis_data(self, key: str) -> bool:
        '''
        :param key: 키로 저장 되어 있는지 확인하는 용도
        :return: 있으면 True, 없으면 False
        '''
        return bool(self.client.exists(key))

    @handle_redis_connection_error
    def hget_redis_data(self, key: str, field: str):
        '''
        :param key: 해시 키
        :param field: 해시 키 밑 지정 필드 값
        :return: 특정 필드 값 조회 (가져오기)
        '''
        return self.client.hget(key, field)

    @handle_redis_connection_error
    def hset_struct_redis_data(self, key: str, data):
        '''
        :param key: Redis 해시 키 값
        :param data: 해시 키 밑 멀티 필드 값 (있으면 덮어 씌움)
        :return:
        '''
        return self.client.hset(key, data)

    @handle_redis_connection_error
    def get_all_document_by_sentence_list(self, key):
        # document 전체 문장 가져오기 by Sentence List
        return self.client.hgetall(key)

    @handle_redis_connection_error
    def save_set_redis_data(self, sent_id, doc_id, text):
        return self.client.hset(sent_id, mapping={"text": text, "doc_id": doc_id})