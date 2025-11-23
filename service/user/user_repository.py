from sqlite3 import IntegrityError
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional

from core.security import hash_password
from models import User
from schemas import UserCreateResponse, ResponseStatus, UserUpdateResponse,UserDeleteResponse, UserDeleteResponseData, UserRePassword


class UserCRUD:
    def __init__(self, db: Session):
        self.db = db

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()

    def get_by_user_id(self, user_id: str)-> Optional[User]:
        return self.db.query(User).filter(User.user_id == user_id).first()

    def set_user(self, user_data: dict, hashed_pw: str):
        try:
            db_user = User(**user_data, hashed_pw=hashed_pw)
            self.db.add(db_user)
            self.db.commit()
            self.db.refresh(db_user)
            return UserCreateResponse(
                status = ResponseStatus.SUCCESS,
                data = db_user
            )
        except IntegrityError:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="데이터 무결성 오류"
            )
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"사용자 생성 실패 : {str(e)}"
            )

    def update_user(self, update_data: dict, cur_user: User):
        if "user_pw" in update_data and update_data["user_pw"]:
            update_data["hashed_pw"] = hash_password(update_data["user_pw"])
            del update_data["user_pw"]

        for key, value in update_data.items():
            setattr(cur_user, key, value)

        try:
            self.db.commit()
            self.db.refresh(cur_user)
            return UserUpdateResponse(
                status=ResponseStatus.SUCCESS,
                data=cur_user
            )
        except Exception as e:
            self.db.rollback()
            raise HTTPException(status_code=500, detail=f"업데이트 실패: {str(e)}")

    def delete_user(self, user_id: str):
        try:
            self.db.delete(user_id)
            self.db.commit()
            return UserDeleteResponse(
                status = ResponseStatus.SUCCESS,
                data = UserDeleteResponseData(
                    user_id = user_id
                )
            )
        except Exception as e:
            return {
                "success": False,
                "message": f"삭제에 실패했습니다. Error: {str(e)}"
            }
    def re_password_edit(self, user: User, user_pw: str):
        user.hashed_pw = hash_password(user_pw)
        try:
            self.db.commit()
            return UserRePassword(
                status = ResponseStatus.SUCCESS
            )
        except Exception as e:
            raise