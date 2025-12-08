from fastapi import Depends
from sqlalchemy.orm import Session
from service.redis.redis_service import RedisClient

from core.interface import AbstractLLMRepository, AbstractCacheClient
from service.llm.llm_repository import LLM_repository
from database.local_develop_session import get_db
# from database.mariadb_session import get_db

def get_db_repo(db: Session = Depends(get_db)) -> AbstractLLMRepository:
    '''
    :param db: 실제 DB 객체를 주입 받음
    :return: 추상 DB 객체를 반환 받아 사용 시에는 추상 객체를 사용
    '''
    return LLM_repository(db = db)

def get_redis_client() -> AbstractCacheClient:
    return RedisClient()