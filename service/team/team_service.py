from core.exceptions import TeamNotFound
from core.security import generate_code_user_id, random_generate_code_user_id
from schemas import TeamGenerateResponse, TeamParticipateResponseData, TeamGenerateResponseData, TeamParticipateResponse, ResponseStatus

class TeamService:
    def __init__(self, crud):
        self.crud = crud

    async def participate_team_by_team_code(self, team_code: str, user_id: str):
        find_team = await self.crud.find_team_by_team_code(team_code=team_code)

        if find_team is None:
            raise TeamNotFound()


        created_user_team = await self.crud.register_team_user(
            team_code=team_code,
            user_id=user_id,
            leader=False
        )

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

        return TeamGenerateResponse(
            status=ResponseStatus.SUCCESS,
            data=TeamGenerateResponseData(
                team_name=team_name,
                user_id=user_id,
                team_owner=True
            )
        )