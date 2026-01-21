import asyncio
#from database.mariadb_session import engine
from sqlalchemy import text

from database.local_develop_session import engine, Base

# 기존 테이블 삭제
async def reset_database():
    async with engine.begin() as conn:
        await conn.execute(text("DROP TABLE IF EXISTS user"))
        print("✅ 테이블 삭제 완료")
        await conn.run_sync(Base.metadata.create_all)
        print("✅ 테이블 재생성 완료")

if __name__ == "__main__":
    asyncio.run(reset_database())