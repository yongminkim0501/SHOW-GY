from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status
from models import User
from schemas.schema import UserCreate, UserResponse

class UserService:
    @staticmethod
    def check_user_exits(db: Session, user_id: str):
        return db.query(User).filter(User.user_id == user_id).first() is not None

    @staticmethod
    def create_user(db: Session, user: UserCreate) -> UserResponse:
        if UserService.check_user_exits(db, user.user_id):
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "이미 등록된 회원"
            )
        try:
            db_user = User(**user.model_dump())
            db.add(db_user)
            db.commit()
            db.refresh(db_user)

            created_user = UserResponse(
                user_id = db_user.user_id,
                nickname=db_user.nickname,
                register_date = db_user.register_date
            )

            return created_user

        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "데이터 무결성 오류"
            )
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail = f"사용자 생성 실패 : {str(e)}"
            )