from fastapi import Depends
from sqlalchemy.orm import Session

from infra.db.local_develop_session import get_db
from infra.redis.redis_config import RedisClient
# from infra.db.mariadb_session import get_db

def get_db(db: Session = Depends(get_db)):
    '''
    :param db: 실제 DB 객체를 주입 받음
    :return: 추상 DB 객체를 반환 받아 사용 시에는 추상 객체를 사용
    '''
    return db

def get_redis_client():
    response = RedisClient().get_redis_client()
    return response