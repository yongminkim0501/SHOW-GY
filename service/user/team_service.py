from models import (Team, UserTeam)
from service.oauth.hash_oauth import generate_code_user_id

class TeamService:
    def __init__(self, crud):
        self.crud = crud

    def participate_team_by_team_code(self, team_code : str, user_id : str):
        find_team =  self.crud.find_team_by_team_code(team_code = team_code)
        try:
            if find_team is not None:
                self.crud.register_team_user(team_code = team_code, user_id = user_id, leader=False)
            return {
                "success": True,
                "detail": "팀 참가에 성공하였습니다."
            }
        except Exception as e:
            self.db.rollback()
            return {
                "success": False,
                "detail": "팀 코드로 팀을 찾지 못했습니다."
            }

    def generate_team_code(self, team_name: str, user_id:str):
        team_code = generate_code_user_id(user_id = user_id)
        try:
            self.crud.register_team(team_code = team_code, team_name = team_name)
            self.crud.register_team_user(team_code = team_code, user_id = user_id, leader=True)

            return {
                "status": "success",
                "data" : team_code,
                "message": "팀 생성에 성공하였습니다."
            }

        except Exception as e:
            self.db.rollback()
            return {
                "status": "success",
                "message" : f"팀 생성에 실패했습니다. error : {str(e)}"
            }