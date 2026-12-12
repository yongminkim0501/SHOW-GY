from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from core.config import settings

# pymysql → aiomysql 비동기 드라이버
ASYNC_MARIADB_URL = settings.MARIADB_URL.replace("pymysql", "aiomysql")

engine = create_async_engine(
    ASYNC_MARIADB_URL,
    echo=False,
    # pool_pre_ping=False: SQLAlchemy 2.0.44 + aiomysql 0.3.2 비호환 회피
    # aiomysql.ping(reconnect=...) 시그니처 차이로 pre_ping 시 매번 TypeError 발생.
    # pool_recycle 로 stale connection 대체 처리.
    pool_pre_ping=False,
    pool_recycle=3600,
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)

Base = declarative_base()

async def get_db():
    async with SessionLocal() as db:
        try:
            yield db
        finally:
            await db.close()
