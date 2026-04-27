from sqlalchemy import update, select, delete

from models import ChatbotSession, ChatMessage

class ChatbotRepository:
    def __init__(self, db):
        self.db = db

    async def save_ai_chat_db(self, session_id, data, role = True):
        try:
            # role이 True면 사람, False면 AI
            chat = ChatMessage(
                session_id = session_id,
                raw_content = data,
                role = role
            )
            self.db.add(chat)
            await self.db.commit()
            await self.db.refresh(chat)
            return chat
        except Exception:
            raise

    async def generate_chat_session(self, session_id, user_id, document_id, title:str = "새로운 대화"):
        try:
            new_session = ChatbotSession(
                id=session_id,
                user_id=user_id,
                document_id=document_id,
                title=title,
            )
            self.db.add(new_session)
            await self.db.commit()
            await self.db.refresh(new_session)
            return new_session

        except Exception:
            await self.db.rollback()
            raise

    async def update_chat_session_for_title(self, session_id, title):
        try:
            # 1. 특정 ID를 가진 세션의 제목을 업데이트하는 쿼리 생성
            stmt = (
                update(ChatbotSession)
                .where(ChatbotSession.id == session_id)
                .values(title=title)
            )
            await self.db.execute(stmt)
            await self.db.commit()
            return True

        except Exception as e:
            await self.db.rollback()
            raise

    async def delete_sessions_by_document(self, document_id: str) -> list[str]:
        """특정 document_id에 연결된 모든 세션을 삭제하고, 삭제된 session_id 목록을 반환."""
        try:
            # 삭제 대상 세션 ID 조회
            stmt = select(ChatbotSession.id).where(ChatbotSession.document_id == document_id)
            result = await self.db.execute(stmt)
            session_ids = list(result.scalars().all())

            if session_ids:
                # ChatMessage 삭제 (FK 관계)
                await self.db.execute(
                    delete(ChatMessage).where(ChatMessage.session_id.in_(session_ids))
                )
                # ChatbotSession 삭제
                await self.db.execute(
                    delete(ChatbotSession).where(ChatbotSession.id.in_(session_ids))
                )
                await self.db.commit()

            return session_ids
        except Exception:
            await self.db.rollback()
            raise

    async def get_sessions_by_document(self, user_id: str, document_id: str) -> list[dict]:
        """특정 사용자+문서의 모든 세션 목록을 최신순으로 반환."""
        stmt = (
            select(
                ChatbotSession.id,
                ChatbotSession.title,
                ChatbotSession.document_id,
            )
            .where(
                ChatbotSession.user_id == user_id,
                ChatbotSession.document_id == document_id,
            )
            .order_by(ChatbotSession.id.desc())
        )
        result = await self.db.execute(stmt)
        return [
            {"session_id": row.id, "title": row.title, "document_id": row.document_id}
            for row in result.all()
        ]

    async def check_session_exists(self, session_id: str) -> bool:
        """
        DB에 해당 session_id가 존재하는지 확인합니다.
        존재하면 True, 없으면 False를 반환합니다.
        """
        try:
            # ID 컬럼만 조회해서 성능 최적화
            stmt = select(ChatbotSession.id).where(ChatbotSession.id == session_id)
            result = await self.db.execute(stmt)

            # 결과가 있으면 True, 없으면 False
            return result.scalars().first() is not None

        except Exception:
            raise
