from starlette.responses import JSONResponse
from fastapi import HTTPException, status

from models import User
from schemas.schema import UserCreate, UserResponse, UserLoginResponse, UserUpdate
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
            user_id=current_user.user_id,
            nickname=current_user.nickname,
            register_date=current_user.register_date,
            access_token = access_token,
            refresh_token = refresh_token,
            token_type = "bearer"
        )

    def create_user(self, user: UserCreate) -> UserResponse:
        if self.crud.get_by_user_id(user.user_id):
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "이미 등록된 회원"
            )
        hashed_password = hash_password(user.user_pw)
        user_data = user.model_dump(exclude={'user_pw'})
        self.crud.set_user(user_data = user_data, hashed_pw = hashed_password)

    def update_user(self, user: UserUpdate, current_user: User):
        cur_user = self.crud.get_by_user_id(current_user.user_id)
        if not cur_user:
            raise HTTPException(status_code = 404, detail="사용자를 찾을 수 없습니다")

        update_data = user.model_dump(exclude_unset = True)

        self.crud.update_user(update_data = update_data, cur_user = cur_user)

    def logout_user(self, token: str, current_user:dict):
        try:
            payload = self.token_repository.decode_jwt(token = token)
            self.token_repository.check_current_user(payload = payload, cur_user_id = current_user["user_id"])
            self.token_repository.set_redis_refresh_token(token = token, user_id=current_user["user_id"])

            return JSONResponse(
                status_code = status.HTTP_200_OK,
                content = {
                    "success": True,
                    "message": "로그아웃에 성공하였습니다."
                }
            )
        except Exception as e:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail = "로그아웃에 실패했습니다."
            )