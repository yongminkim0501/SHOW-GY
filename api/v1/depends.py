from sqlalchemy.orm import Session
from fastapi import Depends, Request

from service.user.user_service import UserCRUD
from service.user.team_service import TeamCRUD
#from database.mariadb_session import get_db
from database.local_develop_session import get_db

def get_user_crud(db: Session = Depends(get_db)):
    return UserCRUD(db)

def get_current_user(request: Request):
    return request.state.user

def get_team_crud(db: Session = Depends(get_db)):
    return TeamCRUD(db)