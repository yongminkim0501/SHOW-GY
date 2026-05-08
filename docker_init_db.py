"""Docker 환경용 DB 테이블 초기화."""
import asyncio
import os
import models  # noqa: F401


async def init_tables():
    if os.getenv("ENV") == "production":
        from database.mariadb_session import engine, Base
    else:
        from database.local_develop_session import engine, Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        print("DB tables initialized")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(init_tables())
