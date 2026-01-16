from core.exceptions import TeamNotFound
from core.security import generate_code_user_id, random_generate_code_user_id
from schemas import TeamGenerateResponse, TeamParticipateResponseData, TeamGenerateResponseData, TeamParticipateResponse, ResponseStatus

class TeamService:
    def __init__(self, crud):
        self.crud = crud

    def participate_team_by_team_code(self, team_code : str, user_id : str):
        find_team =  self.crud.find_team_by_team_code(team_code = team_code)

        if find_team is None:
            raise TeamNotFound()

        created_user_team = self.crud.register_team_user(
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

    def generate_team_code(self, team_name: str, user_id:str):
        team_code = generate_code_user_id(user_id = user_id)
        while True:
            if self.crud.find_team_by_team_code(team_code):
                team_code = random_generate_code_user_id()
            else:
                break

        self.crud.register_team(team_code = team_code, team_name = team_name)
        self.crud.register_team_user(team_code = team_code, user_id = user_id, leader=True)

        #  status 필드 추가
        return TeamGenerateResponse(
            status=ResponseStatus.SUCCESS, 
            data = TeamGenerateResponseData(
                team_name = team_name,
                user_id = user_id,
                team_owner = True
            )
        )