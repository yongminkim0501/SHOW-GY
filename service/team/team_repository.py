from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_, func, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core.exceptions import TeamIntegrityError, TeamAlreadyHasLeader, InternalServerError
from models import UserTeam, Team, TeamJoinRequest, User
from schemas import TeamResponseData


class TeamCRUD:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ─── Team / Membership 조회 ────────────────────────────────────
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

    # ─── Team / Member 변경 ────────────────────────────────────────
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

    # ─── 가입 신청 워크플로우 (TeamJoinRequest) ─────────────────────
    async def _ensure_team_join_request_table(self):
        """로컬 SQLite처럼 마이그레이션이 누락된 환경에서도 신청 API가 바로 동작하도록 보장.
        ProfileImage 와 동일한 패턴."""
        await self.db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS team_join_request (
                    team_id VARCHAR(20) NOT NULL,
                    user_id VARCHAR(20) NOT NULL,
                    status VARCHAR(10) NOT NULL DEFAULT 'pending',
                    requested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    resolved_at TIMESTAMP NULL,
                    PRIMARY KEY (team_id, user_id)
                )
                """
            )
        )
        await self.db.commit()

    async def is_team_member(self, team_code: str, user_id: str) -> bool:
        stmt = select(UserTeam.user_id).where(
            UserTeam.team_id == team_code, UserTeam.user_id == user_id
        )
        result = await self.db.execute(stmt)
        return result.scalars().first() is not None

    async def get_members_with_profile(self, team_code: str):
        """팀 멤버 + 닉네임/이름 함께 반환. 리더가 가장 위로 정렬."""
        stmt = (
            select(
                UserTeam.user_id,
                UserTeam.leader,
                User.nickname,
                User.last_name,
                User.first_name,
                User.email,
            )
            .join(User, User.user_id == UserTeam.user_id, isouter=True)
            .where(UserTeam.team_id == team_code)
            .order_by(UserTeam.leader.desc(), UserTeam.user_id.asc())
        )
        result = await self.db.execute(stmt)
        return [dict(row) for row in result.mappings().all()]

    async def upsert_join_request(self, team_code: str, user_id: str):
        """가입 신청 UPSERT — 같은 (team, user) 중복 신청은 status를 'pending'으로 갱신.
        UserTeam에 이미 있는 사용자는 신청 X (호출자가 사전 검증)."""
        await self._ensure_team_join_request_table()
        stmt = select(TeamJoinRequest).where(
            TeamJoinRequest.team_id == team_code,
            TeamJoinRequest.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        existing = result.scalars().first()
        try:
            if existing:
                existing.status = "pending"
                existing.requested_at = datetime.utcnow()
                existing.resolved_at = None
            else:
                self.db.add(TeamJoinRequest(
                    team_id=team_code,
                    user_id=user_id,
                    status="pending",
                ))
            await self.db.commit()
            return True
        except Exception:
            await self.db.rollback()
            raise

    async def get_pending_requests(self, team_code: str):
        """리더가 보는 대기 목록. 신청자 닉네임/이름까지 join."""
        await self._ensure_team_join_request_table()
        stmt = (
            select(
                TeamJoinRequest.user_id,
                TeamJoinRequest.requested_at,
                User.nickname,
                User.last_name,
                User.first_name,
                User.email,
            )
            .join(User, User.user_id == TeamJoinRequest.user_id, isouter=True)
            .where(
                TeamJoinRequest.team_id == team_code,
                TeamJoinRequest.status == "pending",
            )
            .order_by(TeamJoinRequest.requested_at.asc())
        )
        result = await self.db.execute(stmt)
        return [dict(row) for row in result.mappings().all()]

    async def get_pending_count_for_leader_teams(self, leader_user_id: str):
        """리더가 가진 팀들의 대기 요청 수 — {team_id: count}.
        프론트 카드 배지에 표시용. 한 번의 쿼리로 전부 계산."""
        await self._ensure_team_join_request_table()
        stmt = (
            select(
                TeamJoinRequest.team_id,
                func.count(TeamJoinRequest.user_id).label("cnt"),
            )
            .join(
                UserTeam,
                and_(
                    UserTeam.team_id == TeamJoinRequest.team_id,
                    UserTeam.user_id == leader_user_id,
                    UserTeam.leader == True,
                ),
            )
            .where(TeamJoinRequest.status == "pending")
            .group_by(TeamJoinRequest.team_id)
        )
        result = await self.db.execute(stmt)
        return {row["team_id"]: int(row["cnt"]) for row in result.mappings().all()}

    async def resolve_join_request(self, team_code: str, user_id: str, approve: bool) -> bool:
        """승인/거절 처리. 승인이면 UserTeam insert 까지 한 트랜잭션으로 처리.
        호출자가 리더 권한, 신청 존재 여부를 사전 검증."""
        await self._ensure_team_join_request_table()
        try:
            stmt = (
                update(TeamJoinRequest)
                .where(
                    TeamJoinRequest.team_id == team_code,
                    TeamJoinRequest.user_id == user_id,
                    TeamJoinRequest.status == "pending",
                )
                .values(
                    status="approved" if approve else "rejected",
                    resolved_at=datetime.utcnow(),
                )
            )
            result = await self.db.execute(stmt)
            if result.rowcount == 0:
                await self.db.rollback()
                return False

            if approve and not await self.is_team_member(team_code, user_id):
                self.db.add(UserTeam(
                    team_id=team_code,
                    user_id=user_id,
                    leader=False,
                ))

            await self.db.commit()
            return True
        except Exception:
            await self.db.rollback()
            raise

    async def has_pending_request(self, team_code: str, user_id: str) -> bool:
        await self._ensure_team_join_request_table()
        stmt = select(TeamJoinRequest.user_id).where(
            TeamJoinRequest.team_id == team_code,
            TeamJoinRequest.user_id == user_id,
            TeamJoinRequest.status == "pending",
        )
        result = await self.db.execute(stmt)
        return result.scalars().first() is not None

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