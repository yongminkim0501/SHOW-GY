import asyncio
from sqlalchemy import delete
# 비동기 세션을 위해 AsyncSession 임포트
from sqlalchemy.ext.asyncio import AsyncSession
from models import User
# local_develop_session에서 비동기 전용 세션 생성기(예: AsyncSessionLocal)를 가져오는 것이 좋습니다.
# 만약 없다면 get_db를 활용하되 비동기 방식으로 호출해야 합니다.
from database.local_develop_session import engine


async def clear_user_data():
    """비동기 세션을 연결하여 User 테이블의 모든 데이터를 삭제합니다."""
    # 비동기 세션 생성
    async_session = AsyncSession(engine)

    try:
        async with async_session as db:
            print("--- 데이터 삭제 시작 ---")

            # 1. User 테이블의 모든 레코드 삭제 (SQLAlchemy 2.0 비동기 스타일)
            # await db.execute(delete(User)) 를 사용합니다.
            result = await db.execute(delete(User))
            deleted_count = result.rowcount  # 삭제된 행 수 확인

            # 2. 변경 사항 커밋
            await db.commit()
            print(f"✅ User 테이블에서 총 {deleted_count}개 레코드 삭제 완료.")

    except Exception as e:
        print(f"❌ 오류 발생: {e}")
        await async_session.rollback()

    finally:
        # 3. 세션 닫기
        await async_session.close()


if __name__ == "__main__":
    asyncio.run(clear_user_data())