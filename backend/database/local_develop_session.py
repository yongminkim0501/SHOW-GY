# show-gy-backend/database/local_develop_session.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base


SQLALCHEMY_DATABASE_URL = "sqlite+aiosqlite:///./showgy.db"

# 비동기 엔진 생성
engine = create_async_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False
)

# 비동기 세션 생성기
SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False  
)

Base = declarative_base()

# 비동기 제너레이터 
async def get_db():
    async with SessionLocal() as db:
        try:
            yield db
        finally:
            await db.close()