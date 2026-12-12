import asyncio
from sqlalchemy import text
# 비동기 엔진을 가져옵니다.
from database.local_develop_session import engine


async def show_all_tables():
    # 1. 비동기 연결 (async with 사용)
    async with engine.connect() as conn:
        print("--- DB 연결 성공, 테이블 목록 조회 시작 ---")

        # 2. SQL 실행 (await 사용)
        result = await conn.execute(text("SHOW TABLES"))

        # 3. 결과 가져오기
        tables = result.fetchall()

        if tables:
            print("📋 테이블 목록:")
            for table in tables:
                # 결과는 튜플 형태이므로 첫 번째 요소를 출력
                print(f"  - {table[0]}")
        else:
            print("❌ 테이블이 없습니다.")


if __name__ == "__main__":
    # 비동기 함수 실행
    asyncio.run(show_all_tables())