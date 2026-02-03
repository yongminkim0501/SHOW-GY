from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from core.config import settings

engine = create_engine(settings.MARIADB_URL) #환경 변수 설정 예정
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


'''
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from core.config import settings

# pymysql -> aiomysql로 드라이버 교체
# config.py를 수정하지 않고 여기서 처리하여 기존 구조 유지
ASYNC_MARIADB_URL = settings.MARIADB_URL.replace("pymysql", "aiomysql")

# 비동기 엔진
engine = create_async_engine(
    ASYNC_MARIADB_URL,
    echo=False,
    pool_pre_ping=True
)

#  비동기 세션
SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False
)

Base = declarative_base()

#  비동기 제너레이터
async def get_db():
    async with SessionLocal() as db:
        try:
            yield db
        finally:
            await db.close()

'''