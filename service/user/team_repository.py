from sqlalchemy.orm import Session
from models import UserTeam, Team

class TeamCRUD:
    def __init__(self, db: Session):
        self.db = db

    def find_team_by_team_code(self, team_code: str):
        return self.db.query(Team).filter(Team.team_id == team_code).first()

    def register_team(self, team_code: str, team_name: str):
        try:
            db_team = Team(
                team_id = team_code,
                team_name = team_name
            )
            self.db.add(db_team)
            self.db.commit()
            self.db.refresh(db_team)
            return {
                "success": True,
                "detail": "팀 생성에 성공하였습니다."
            }
        except Exception as e:
            self.db.rollback()
            return {
                "success": False,
                "detail": f"팀 생성에 실패했습니다. error : {str(e)}"
            }
    def register_team_user(self, team_code: str, user_id:str, leader:bool):
        try:
            db_team_user = UserTeam(
                user_id = user_id,
                team_id = team_code,
                leader = leader
            )
            self.db.add(db_team_user)
            self.db.commit()
            self.db.refresh(db_team_user)
            return {
                "success": True,
                "detail": "팀 참가에 성공했습니다."
            }
        except Exception as e:
            self.db.rollback()
            return {
                "success": False
                "detail": f"팀 참가에 실패했습니다. {str(e)}"
            }