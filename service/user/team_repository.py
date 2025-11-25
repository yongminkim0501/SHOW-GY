from sqlalchemy.orm import Session
from models import UserTeam, Team

class TeamCRUD:
    def __init__(self, db: Session):
        self.db = db

    def find_team_by_team_code(self, team_code: str):
        return self.db.query(Team).filter(Team.team_id == team_code).first()

    def find_all_team_member(self, team_code: str):
        return self.db.query(UserTeam).filter(UserTeam.team_id == team_code)

    def find_member_participate(self, member_id: str):
        return self.db.query(UserTeam).filter(UserTeam.user_id == member_id)

    def register_team(self, team_code: str, team_name: str):
        try:
            db_team = Team(
                team_id = team_code,
                team_name = team_name
            )
            self.db.add(db_team)
            self.db.commit()
            self.db.refresh(db_team)
            return True
        except Exception as e:
            self.db.rollback()
            raise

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
            return True
        except Exception as e:
            self.db.rollback()
            raise