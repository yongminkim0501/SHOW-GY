from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status
from typing import Optional

from models import User
from schemas.schema import UserCreate, UserResponse

class UserCRUD:
    def __init__(self, db: Session):
        self.db = db

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()

    def get_by_user_id(self, user_id: str)-> Optional[User]:
        return self.db.query(User).filter(User.user_id == user_id).first()

    def check_user_exits(self, user_id: str):
        return self.db.query(User).filter(User.user_id == user_id).first() is not None

    def create_user(self, user: UserCreate) -> UserResponse:
        if self.check_user_exits(user.user_id):
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "이미 등록된 회원"
            )
        try:
            db_user = User(**user.model_dump())
            self.db.add(db_user)
            self.db.commit()
            self.db.refresh(db_user)

            created_user = UserResponse(
                user_id = db_user.user_id,
                nickname=db_user.nickname,
                register_date = db_user.register_date
            )

            return created_user

        except IntegrityError:
            self.db.rollback()
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "데이터 무결성 오류"
            )
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail = f"사용자 생성 실패 : {str(e)}"
            )