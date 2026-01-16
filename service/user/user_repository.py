from sqlite3 import IntegrityError
from sqlalchemy.orm import Session
from typing import Optional

from core.exceptions import DatabaseIntegrityError, InternalServerError, UserFailUpdate, UserFailDelete, \
    UserRePasswordFail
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
        except IntegrityError as e:
            self.db.rollback()
            raise DatabaseIntegrityError(detail=str(e))

        except Exception as e:
            self.db.rollback()
            raise InternalServerError(detail=str(e))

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
        except IntegrityError as e:
            self.db.rollback()
            raise DatabaseIntegrityError(detail=str(e))

        except Exception as e:
            self.db.rollback()
            raise UserFailUpdate(detail = str(e))

    def delete_user(self, user_id: str):
        try:
            # [수정 1] ID로 객체를 먼저 조회해야 삭제 가능
            user = self.get_by_user_id(user_id)
            if not user:
                # 삭제할 유저가 없으면 에러 발생
                raise UserFailDelete(detail="User not found")

            # [수정 2] 조회된 객체를 삭제
            self.db.delete(user)
            self.db.commit()
            
            return UserDeleteResponse(
                status = ResponseStatus.SUCCESS,
                data = UserDeleteResponseData(
                    user_id = user_id
                )
            )
        except Exception as e:
            self.db.rollback()
            # [수정 3] Exception 객체를 리턴하지 말고 raise 해야 함
            raise UserFailDelete(detail = str(e))

    def re_password_edit(self, user: User, user_pw: str):
        user.hashed_pw = hash_password(user_pw)
        try:
            self.db.commit()
            return UserRePassword(
                status = ResponseStatus.SUCCESS
            )
        except Exception as e:
            raise UserRePasswordFail(detail = str(e))