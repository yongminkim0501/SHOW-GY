from fastapi import HTTPException, status

from models import User
from schemas import UserLoginResponse, ResponseStatus, UserLoginResponseData, UserCreate, UserCreateResponse, UserUpdateResponse, UserUpdate
from core.security import hash_password, verify_password, create_jwt_token


class UserService:
    def __init__(self, crud, token_repository):
        self.crud = crud
        self.token_repository = token_repository

    def login_user(self, user_id: str, user_pw: str)->UserLoginResponse:
        current_user = self.crud.get_by_user_id(user_id)

        if not current_user:
            raise HTTPException(status_code=401, detail="사용자를 찾을 수 없습니다")

        if not verify_password(user_pw, current_user.hashed_pw):
            raise HTTPException(status_code=401, detail="비밀번호가 일치하지 않습니다")

        access_token = create_jwt_token(user_id = user_id, type ="access")
        refresh_token = create_jwt_token(user_id = user_id, type="refresh")

        return UserLoginResponse(
            status = ResponseStatus.SUCCESS,
            data = UserLoginResponseData(
                user_id = current_user.user_id,
                nickname = current_user.nickname,
                register_date = current_user.register_date,
                access_token = access_token,
                refresh_token = refresh_token,
                token_type = "bearer"
            )
        )

    def create_user(self, user: UserCreate) -> UserCreateResponse:
        if self.crud.get_by_user_id(user.user_id):
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "이미 등록된 회원"
            )
        hashed_password = hash_password(user.user_pw)
        user_data = user.model_dump(exclude={'user_pw'})
        return self.crud.set_user(user_data = user_data, hashed_pw = hashed_password)

    def update_user(self, user: UserUpdate, current_user: User):
        cur_user = self.crud.get_by_user_id(current_user.user_id)
        if not cur_user:
            raise HTTPException(status_code = 404, detail="사용자를 찾을 수 없습니다")

        update_data = user.model_dump(exclude_unset = True)

        self.crud.update_user(update_data = update_data, cur_user = cur_user)

    def delete_user(self, current_user: User):
        return self.crud.delete_user(user_id = current_user.user_id)

    def register_re_password(self, user_id : str, user_pw: str):
        cur_user = self.crud.get_by_user_id(user_id = user_id)
        return self.crud.re_password_edit(user = cur_user, user_pw = user_pw)

