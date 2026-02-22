from core.document_path import create_team_directory, create_user_directory
from core.exceptions import TeamNotFound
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
        find_team = await self.crud.find_team_by_team_code(team_code=team_code)

        if find_team is None:
            raise TeamNotFound()


        created_user_team = await self.crud.register_team_user(
            team_code=team_code,
            user_id=user_id,
            leader=False
        )
        create_user_directory(team_id = team_code, user_id = user_id)

        return TeamParticipateResponse(
            status=ResponseStatus.SUCCESS,
            data=TeamParticipateResponseData(
                team_name=find_team.team_name,
                user_id=user_id,
                team_owner=created_user_team.leader
            )
        )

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