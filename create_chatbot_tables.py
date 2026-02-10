"""
누락된 챗봇 테이블(chatbot_session, chatbot_message)만 생성합니다.
기존 테이블/데이터는 건드리지 않습니다.
"""
import asyncio
from database.local_develop_session import engine, Base
from models import ChatbotSession, ChatMessage  # noqa: F401 - 테이블 메타데이터 등록용


async def create_missing_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✅ 누락된 테이블 생성 완료 (chatbot_session, chatbot_message 등)")


if __name__ == "__main__":
    asyncio.run(create_missing_tables())
