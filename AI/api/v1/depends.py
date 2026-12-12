from fastapi import Depends
from sqlalchemy.orm import Session

import os
if os.getenv("ENV", "local") == "production":
    from infra.db.mariadb_session import get_db
else:
    from infra.db.local_develop_session import get_db
from infra.redis.redis_config import RedisClient

# 1. DB 주입 (SQLAlchemy는 동기 방식인 경우 그대로 유지, 비동기인 경우 async def로 변경 가능)
def get_db_session(db: Session = Depends(get_db)):
    '''
    :param db: 실제 DB 객체를 주입 받음
    :return: 추상 DB 객체를 반환 받아 사용 시에는 추상 객체를 사용
    '''
    return db

async def get_redis_client():
    redis_service = RedisClient()
    response = await redis_service.get_redis_client()
    return response
