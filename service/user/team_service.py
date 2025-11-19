from sqlalchemy.orm import Session
from fastapi import status, HTTPException

from models import (Team, UserTeam)
from service.oauth.hash_oauth import generate_code_user_id

class TeamCRUD:
    def __init__(self, db: Session):
        self.db = db

    def participate_team_by_team_code(self, team_code : str, user_id : str):
        find_team =  self.find_team_by_team_code(team_code = team_code)
        try:
            if find_team is not None:
                db_user_team = UserTeam(
                    user_id = user_id,
                    team_id = team_code,
                    leader = False
                )
                self.db.add(db_user_team)
                self.db.commit()
                self.db.refresh(db_user_team)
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

    def find_team_by_team_code(self, team_code: str):
        return self.db.query(Team).filter(Team.team_id == team_code).first()

    def generate_team_code(self, team_name: str, user_id:str):
        team_code = generate_code_user_id(user_id = user_id)
        try:
            db_team = Team(
                team_id = team_code,
                team_name = team_name
            )
            db_team_user = UserTeam(
                user_id = user_id,
                team_id = team_code,
                leader = True
            )
            self.db.add(db_team)
            self.db.add(db_team_user)
            self.db.commit()
            self.db.refresh(db_team)
            self.db.refresh(db_team_user)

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