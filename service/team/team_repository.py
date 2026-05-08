from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core.exceptions import TeamIntegrityError, TeamAlreadyHasLeader, InternalServerError
from models import UserTeam, Team
from schemas import TeamResponseData


class TeamCRUD:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_team_code_by_team_name_repo(self, team_name: str):
        stmt = (
            select(Team)
            .where(Team.team_name.contains(team_name))
            .limit(1)
        )

        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def find_all_team_by_user_id(self, user_id: str)->list[TeamResponseData]:
        stmt = select(UserTeam.team_id, UserTeam.leader).where(UserTeam.user_id == user_id)
        result = await self.db.execute(stmt)
        user_teams = result.mappings().all()
        if not user_teams:
            return []
        team_ids = [ut["team_id"] for ut in user_teams]
        leader_map = {ut["team_id"]: ut["leader"] for ut in user_teams}
        stmt = select(Team.team_name, Team.team_id).where(Team.team_id.in_(team_ids))
        final_result = await self.db.execute(stmt)
        data = final_result.mappings().all()
        return [
            TeamResponseData(
                team_name=item["team_name"],
                team_id=item["team_id"],
                team_code=item["team_id"],
                team_owner=leader_map.get(item["team_id"], False)
            )
            for item in data
        ]

    async def find_team_by_user_id(self, user_id: str):
        stmt = select(UserTeam.team_id).where(UserTeam.user_id == user_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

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
        try:
            stmt = select(UserTeam).where(
                UserTeam.team_id == team_code,
                UserTeam.leader == True
            )
            result = await self.db.execute(stmt)
            return result.scalars().first()
        except Exception:
            raise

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

    async def delete_user_from_team(self, team_code: str, user_id: str) -> bool:
        """
        UserTeam 테이블에서 특정 유저와 팀의 연결 데이터를 삭제합니다. (팀 나가기)
        """
        try:
            stmt = (
                delete(UserTeam)
                .where(
                    and_(
                        UserTeam.team_id == team_code,
                        UserTeam.user_id == user_id
                    )
                )
            )

            result = await self.db.execute(stmt)

            if result.rowcount > 0:
                await self.db.commit()
                return True

            return False

        except SQLAlchemyError as e:
            await self.db.rollback()
            raise InternalServerError(detail=f"DB 삭제 작업 중 오류: {str(e)}")

    async def check_is_leader(self, team_code: str, user_id: str) -> bool:
        """
        탈퇴 전 해당 유저가 리더인지 확인하는 보조 메서드
        """
        stmt = (
            select(UserTeam.leader)
            .where(
                and_(
                    UserTeam.team_id == team_code,
                    UserTeam.user_id == user_id
                )
            )
        )
        result = await self.db.execute(stmt)
        return result.scalars().first() is True

    async def delete_team_member(self, team_code: str, delete_member: list[str]) -> bool:
        try:
            stmt = (
                delete(UserTeam)
                .where(
                    and_(
                        UserTeam.team_id == team_code,
                        UserTeam.user_id.in_(delete_member)
                    )
                )
            )
            result = await self.db.execute(stmt)

            await self.db.commit()

            return True

        except SQLAlchemyError as e:
            await self.db.rollback()
            raise InternalServerError(detail=f"멤버 삭제 중 DB 오류 발생: {str(e)}")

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