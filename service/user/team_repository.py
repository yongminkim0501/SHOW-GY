from sqlite3 import IntegrityError

from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from core.exceptions import TeamIntegrityError, TeamAlreadyHasLeader, InternalServerError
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

    def get_leader_by_team_code(self, team_code:str):
        stmt = select(UserTeam).where(
            UserTeam.team_id == team_code,
            UserTeam.leader == True
        )
        result = self.db.execute(stmt).scalars().first()

        return result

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

        except IntegrityError as e:
            self.db.rollback()
            raise TeamIntegrityError(detail = str(e))

        except SQLAlchemyError as e:
            self.db.rollback()
            raise InternalServerError(detail=f"DB 작업 중 일반 오류 발생: {str(e)}")

        except Exception as e:
            self.db.rollback()
            raise InternalServerError(detail=f"예상치 못한 시스템 오류:{str(e)}")

    def register_team_user(self, team_code: str, user_id:str, leader:bool):
        try:
            if leader:
                if self.get_leader_by_team_code(team_code = team_code):
                    raise TeamAlreadyHasLeader()

            db_team_user = UserTeam(
                user_id = user_id,
                team_id = team_code,
                leader = leader
            )

            self.db.add(db_team_user)
            self.db.commit()
            self.db.refresh(db_team_user)

            return db_team_user

        except IntegrityError as e:
            raise TeamIntegrityError(detail = str(e))

        except SQLAlchemyError as e:
            self.db.rollback()
            raise InternalServerError(detail=f"DB 작업 중 일반 오류 발생: {str(e)}")

        except Exception as e:
            self.db.rollback()
            raise InternalServerError(detail=f"예상치 못한 시스템 오류:{str(e)}")