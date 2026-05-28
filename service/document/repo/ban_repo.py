from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core.exceptions import DatabaseIntegrityError
from models import UserTeam, BanWord, BanContext
'''
class UserTeam(Base):
    __tablename__ = "userteam"
    team_id = Column(VARCHAR(20), primary_key=True, nullable=False, index=True)
    user_id = Column(VARCHAR(20), primary_key=True, nullable=False, index=True)
    leader = Column(BOOLEAN, nullable=False)
'''
class BanRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_ban_word_list(self, approver_id: str) -> list[str]:
        """승인자의 금칙어 리스트 조회."""
        stmt = select(BanWord.ban_word_list).where(BanWord.approver_id == approver_id)
        result = await self.db.execute(stmt)
        data = result.scalars().first()
        return data if isinstance(data, list) else []

    async def get_ban_context(self, approver_id: str):
        """승인자의 금칙 문맥 조회."""
        stmt = select(BanContext.ban_context).where(BanContext.approver_id == approver_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def check_team_leader(self, user_id):
        stmt = select(UserTeam).where(
            UserTeam.user_id == user_id,
            UserTeam.leader == True
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def create_banlist_word(self, ban_word_list, user_id):
        try:
            db_ban_word_list = BanWord(
                approver_id=user_id,
                ban_word_list=ban_word_list
            )
            self.db.add(db_ban_word_list)
            await self.db.commit()
            await self.db.refresh(db_ban_word_list)
            return True
        except Exception as e:
            await self.db.rollback()
            raise DatabaseIntegrityError(detail=str(e))

    async def create_banlist_context(self, ban_context, user_id):
        try:
            db_ban_list_context = BanContext(
                approver_id=user_id,
                ban_context=ban_context
            )
            self.db.add(db_ban_list_context)
            await self.db.commit()
            await self.db.refresh(db_ban_list_context)
            return True
        except Exception as e:
            await self.db.rollback()
            raise DatabaseIntegrityError(detail=str(e))

    async def insert_ban_word(self, approver_id: str, new_words: list):
        # 조회 로직 변경
        stmt = select(BanWord).where(BanWord.approver_id == approver_id)
        result = await self.db.execute(stmt)
        record = result.scalars().first()

        if record:
            current_list = record.ban_word_list if record.ban_word_list else []
            updated_list = list(set(current_list + new_words))
            record.ban_word_list = updated_list
        else:
            record = BanWord(approver_id=approver_id, ban_word_list=new_words)
            self.db.add(record)

        await self.db.commit()
        # refresh가 필요하면 await self.db.refresh(record) 추가
        return record

    async def update_ban_word(self, approver_id: str, ban_word: list):
        try:
            stmt = select(BanWord).where(BanWord.approver_id == approver_id)
            result = await self.db.execute(stmt)
            record = result.scalars().first()
            
            if record:
                record.ban_word_list = ban_word
            else:
                 update_db_ban_word = BanWord(
                    approver_id=approver_id,
                    ban_word_list=ban_word
                )
                 self.db.add(update_db_ban_word)

            await self.db.commit()
            if record:
                await self.db.refresh(record)
                return record
            await self.db.refresh(update_db_ban_word)
            return update_db_ban_word
        except Exception:
            await self.db.rollback()
            raise

    async def update_ban_context(self, approver_id: str, ban_context: str):
        try:
            stmt = select(BanContext).where(BanContext.approver_id == approver_id)
            result = await self.db.execute(stmt)
            record = result.scalars().first()
            if record:
                record.ban_context = ban_context
                await self.db.commit()
                await self.db.refresh(record)
                return record
            new_record = BanContext(approver_id=approver_id, ban_context=ban_context)
            self.db.add(new_record)
            await self.db.commit()
            await self.db.refresh(new_record)
            return new_record
        except Exception:
            await self.db.rollback()
            raise