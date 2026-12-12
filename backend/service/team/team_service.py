from core.document_path import create_team_directory, create_user_directory
from core.exceptions import (
    AlreadyPendingJoinRequest,
    AlreadyTeamMember,
    JoinRequestNotFound,
    NotTeamLeader,
    TeamNotFound,
)
from core.security import generate_code_user_id, random_generate_code_user_id
from schemas.schema_base import ResponseStatus
from schemas.team_schema import (
    TeamGenerateResponse,
    TeamGenerateResponseData,
    TeamMemberDataResponse,
    TeamMemberEditResponse,
    TeamParticipateResponse,
    TeamParticipateResponseData,
    TeamUserQuitResponse,
)
from schemas import UserTeamResponse, TeamResponseData


class TeamService:
    def __init__(self, crud):
        self.crud = crud

    async def get_all_team_name_by_user_id(self, user_id: str)->UserTeamResponse:
        try:
            find_all_team : TeamResponseData = await self.crud.find_all_team_by_user_id(user_id = user_id)
            return UserTeamResponse(
                status = "success",
                data = find_all_team
            )
        except Exception:
            raise

    async def get_team_code_by_team_name(self, team_name: str):
        try:
            team_code = await self.crud.get_team_code_by_team_name_repo(team_name=team_name)
            return team_code
        except Exception :
            raise

    async def get_leader_id_by_team_code(self, team_code : str):
        try:
            leader_obj = await self.crud.get_leader_by_team_code(team_code = team_code)
            return leader_obj.user_id
        except Exception:
            raise

    async def get_team_by_user_id(self, user_id : str):
        try:
            team_id = await self.crud.find_team_by_user_id(user_id = user_id)
            return team_id
        except Exception:
            raise

    async def member_edit(self, team_code : str, delete_member: list[str], user_id : str)->TeamMemberEditResponse:
        try:
            leader_check = await self.crud.check_is_leader(team_code = team_code, user_id = user_id)

            if not leader_check:
                return False # 미스매치 에러

            await self.crud.delete_team_member(team_code = team_code, delete_member = delete_member)

            data = await self.crud.find_all_team_member(team_code = team_code)
            member_ids:list[str] = [member.user_id for member in data]

            return TeamMemberEditResponse(
                status = "success", #-> 이 부분 좀 정제
                team_data = TeamMemberDataResponse(
                    data = member_ids
                ),
            )

        except Exception:
            raise

    async def quit_user(self, team_code : str, user_id : str)->TeamUserQuitResponse:
        try:
            status = "success"
            check = await self.crud.delete_user_from_team(team_code = team_code, user_id = user_id)
            if not check :
                status = "False"

            return TeamUserQuitResponse(
                status = status
            )

        except Exception:
            raise

    async def participate_team_by_team_code(self, team_code: str, user_id: str):
        """팀 참가는 즉시 가입이 아닌 '신청'으로 동작. 리더가 승인해야 실제 멤버가 됨.

        - 팀 없음: TeamNotFound
        - 이미 멤버: AlreadyTeamMember
        - 이미 대기중: AlreadyPendingJoinRequest (멱등성 위해 다시 신청해도 갱신만 됨)
        - 그 외: pending 상태로 TeamJoinRequest insert/update
        """
        find_team = await self.crud.find_team_by_team_code(team_code=team_code)
        if find_team is None:
            raise TeamNotFound()

        if await self.crud.is_team_member(team_code=team_code, user_id=user_id):
            raise AlreadyTeamMember()

        if await self.crud.has_pending_request(team_code=team_code, user_id=user_id):
            raise AlreadyPendingJoinRequest()

        await self.crud.upsert_join_request(team_code=team_code, user_id=user_id)

        return TeamParticipateResponse(
            status=ResponseStatus.SUCCESS,
            data=TeamParticipateResponseData(
                team_name=find_team.team_name,
                user_id=user_id,
                team_owner=False,  # 승인 전이라 항상 False
            ),
            message="가입 신청이 접수되었습니다. 팀장 승인 후 멤버로 추가됩니다.",
        )

    async def list_team_members(self, team_code: str, requester_id: str):
        """팀 멤버 목록 — 팀에 속한 사람만 조회 가능."""
        if not await self.crud.is_team_member(team_code=team_code, user_id=requester_id):
            raise NotTeamLeader()  # 팀원 아닌 사람의 접근은 권한 없음 처리
        return await self.crud.get_members_with_profile(team_code=team_code)

    async def list_pending_requests(self, team_code: str, requester_id: str):
        """리더 전용: 대기 중인 가입 신청 목록."""
        if not await self.crud.check_is_leader(team_code=team_code, user_id=requester_id):
            raise NotTeamLeader()
        return await self.crud.get_pending_requests(team_code=team_code)

    async def get_my_leader_pending_counts(self, requester_id: str):
        """프론트 카드 배지용 — 본인이 리더인 팀들의 대기 요청 수 맵."""
        return await self.crud.get_pending_count_for_leader_teams(leader_user_id=requester_id)

    async def resolve_join_request(self, team_code: str, target_user_id: str, requester_id: str, approve: bool):
        """승인 또는 거절 — 리더만. 승인 시 UserTeam 등록 + 사용자 디렉토리 생성."""
        if not await self.crud.check_is_leader(team_code=team_code, user_id=requester_id):
            raise NotTeamLeader()

        ok = await self.crud.resolve_join_request(
            team_code=team_code, user_id=target_user_id, approve=approve
        )
        if not ok:
            raise JoinRequestNotFound()

        if approve:
            try:
                create_user_directory(team_id=team_code, user_id=target_user_id)
            except Exception:
                # 디렉토리 생성 실패는 가입 흐름 자체를 막지 않음 (사용자 첫 업로드 때 _touch 로 보강됨)
                pass
        return True

    async def generate_team_code(self, team_name: str, user_id: str):
        team_code = generate_code_user_id(user_id=user_id)
        while True:

            if await self.crud.find_team_by_team_code(team_code):
                team_code = random_generate_code_user_id()
            else:
                break

        await self.crud.register_team(team_code=team_code, team_name=team_name)
        await self.crud.register_team_user(team_code=team_code, user_id=user_id, leader=True)

        try:
            create_team_directory(team_id = team_code, team_leader_id=user_id)
        except Exception:
            # 예외 처리 코드 추가해야함
            raise

        return TeamGenerateResponse(
            status=ResponseStatus.SUCCESS,
            data=TeamGenerateResponseData(
                team_name=team_name,
                team_code = team_code,
                user_id=user_id,
                team_owner=True
            )
        )