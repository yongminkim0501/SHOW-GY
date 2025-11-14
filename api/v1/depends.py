from sqlalchemy.orm import Session
from fastapi import Depends

from service.user.user_service import UserCRUD
from database.mariadb_session import get_db

def get_user_crud(db: Session = Depends(get_db)):
    return UserCRUD(db)
