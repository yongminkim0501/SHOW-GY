from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core.exceptions import TeamIntegrityError, TeamAlreadyHasLeader, InternalServerError
from models import UserTeam, Team

class TeamCRUD:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def find_team_by_team_code(self, team_code: str):
        stmt = select(Team).where(Team.team_id == team_code)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def find_all_team_member(self, team_code: str):
        stmt = select(UserTeam).where(UserTeam.team_id == team_code)
        result = await self.db.execute(stmt)
        return result.scalars().all() # 리스트 반환 시 all() 사용

    async def find_member_participate(self, member_id: str):
        stmt = select(UserTeam).where(UserTeam.user_id == member_id)
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_leader_by_team_code(self, team_code: str):
        stmt = select(UserTeam).where(
            UserTeam.team_id == team_code,
            UserTeam.leader == True
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def register_team(self, team_code: str, team_name: str):
        try:
            db_team = Team(
                team_id=team_code,
                team_name=team_name
            )
            self.db.add(db_team)
            await self.db.commit()
            await self.db.refresh(db_team)
            return True

        except IntegrityError as e:
            await self.db.rollback()
            raise TeamIntegrityError(detail=str(e))
        except Exception as e:
            await self.db.rollback()
            raise InternalServerError(detail=f"예상치 못한 시스템 오류:{str(e)}")

    async def register_team_user(self, team_code: str, user_id: str, leader: bool):
        try:
            if leader:
                # await 추가
                if await self.get_leader_by_team_code(team_code=team_code):
                    raise TeamAlreadyHasLeader()

            db_team_user = UserTeam(
                user_id=user_id,
                team_id=team_code,
                leader=leader
            )

            self.db.add(db_team_user)
            await self.db.commit()
            await self.db.refresh(db_team_user)

            return db_team_user

        except IntegrityError as e:
            await self.db.rollback()
            raise TeamIntegrityError(detail=str(e))
        except Exception as e:
            await self.db.rollback()
            raise InternalServerError(detail=f"예상치 못한 시스템 오류:{str(e)}")