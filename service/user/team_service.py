from models import (Team, UserTeam)
from core.security import generate_code_user_id

class TeamService:
    def __init__(self, crud):
        self.crud = crud

    def participate_team_by_team_code(self, team_code : str, user_id : str):
        find_team =  self.crud.find_team_by_team_code(team_code = team_code)
        if find_team is not None:
            self.crud.register_team_user(team_code = team_code, user_id = user_id, leader=False)

    def generate_team_code(self, team_name: str, user_id:str):
        team_code = generate_code_user_id(user_id = user_id)
        self.crud.register_team(team_code = team_code, team_name = team_name)
        self.crud.register_team_user(team_code = team_code, user_id = user_id, leader=True)
