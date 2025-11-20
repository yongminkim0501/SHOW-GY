from sqlalchemy.orm import Session
from typing import Optional

from models import User


class UserCRUD:
    def __init__(self, db: Session):
        self.db = db

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()

    def get_by_user_id(self, user_id: str)-> Optional[User]:
        return self.db.query(User).filter(User.user_id == user_id).first()