from typing import Any

from fastapi import Response

from core.config import settings
from core.exceptions import InvalidPassword, UserAlradyExistsByUserID, UserNotFound
from core.security import create_jwt_token, hash_password, verify_password
from models import User
from schemas.schema_base import ResponseStatus
from schemas.user_schema import (
    UserMeResponse,
    UserCreate,
    UserCreateResponse,
    UserIDCheckResponse,
    UserLoginResponse,
    UserLoginResponseData,
    UserUpdate,
    TempProfileImageResponse,
    SaveProfileImageResponse,
    GetProfileImageResponse
)

class UserService:
    def __init__(self, crud, token_repository=None):
        self.crud = crud
        self.token_repository = token_repository

    async def get_user_data(self, user_id: str) -> UserMeResponse | Any:
        current_user = await self.crud.get_by_user_id(user_id=user_id)

        data=UserLoginResponseData(
            user_id=current_user.user_id,
            nickname=current_user.nickname,
            last_name=current_user.last_name,
            first_name=current_user.first_name,
            email=current_user.email,
            register_date=current_user.register_date,
        )
        return UserMeResponse(
            status = "success",
            data = data
        )

    async def temp_profile(self, file_content, temp_name: str) -> TempProfileImageResponse:
        path = await self.crud.temp_profile(file_content = file_content, temp_name = temp_name)
        return TempProfileImageResponse(
            status = "success",
            profile_path= path
        )

    async def save_profile_image(
        self,
        file_content,
        user_id: str,
        file_name: str,
        before_file_path: str | None,
        temp_file_path: str | None,
    ) -> SaveProfileImageResponse:
        path = await self.crud.save_profile_image_path(
            file_content = file_content,
            user_id = user_id,
            file_name = file_name,
            before_file_path = before_file_path,
            temp_file_path = temp_file_path,
        )
        return SaveProfileImageResponse(
            status = "success",
            profile_path= path
        )

    async def get_profile_image(self, user_id : str) -> GetProfileImageResponse:
        path = await self.crud.get_profile_image_path(user_id = user_id)
        return GetProfileImageResponse(
            status = "success",
            profile_path= path
        )

    async def check_id(self, user_id: str) -> UserIDCheckResponse:
        check = await self.crud.get_by_user_id(user_id)

        if not check:
            return UserIDCheckResponse()

        return UserIDCheckResponse(message="이미 가입되어 있는 ID 입니다.")

    async def login_user(self, response: Response, user_id: str, user_pw: str) -> UserLoginResponse:
        current_user = await self.crud.get_by_user_id(user_id)

        if not current_user:
            raise UserNotFound()

        if not verify_password(user_pw, current_user.hashed_pw):
            raise InvalidPassword()

        access_token = create_jwt_token(user_id=user_id, type="access")
        refresh_token = create_jwt_token(user_id=user_id, type="refresh")

        await self.token_repository.save_token(token=refresh_token, user_id=user_id)

        # secure=False: 개발 환경(HTTP localhost)에서 쿠키 정상 동작 보장
        # 운영(HTTPS) 배포 시 ENV=production 체크 후 secure=True로 전환
        _secure = settings.ENV == "production"
        # 운영 시 .show-gy.com 으로 도메인 명시 — www / api 서브도메인 간 쿠키 공유
        # (명시 안 하면 응답 호스트(api.show-gy.com)에만 박혀서 일부 환경에서 새 쿠키 미반영)
        _cookie_kwargs = {"domain": ".show-gy.com"} if _secure else {}
        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            secure=_secure,
            samesite="lax",
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            **_cookie_kwargs,
        )
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=_secure,
            samesite="lax",
            max_age=settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60,
            **_cookie_kwargs,
        )

        return UserLoginResponse(
            status=ResponseStatus.SUCCESS,
            data=UserLoginResponseData(
                user_id=current_user.user_id,
                nickname=current_user.nickname,
                last_name=current_user.last_name,
                first_name=current_user.first_name,
                email=current_user.email,
                register_date=current_user.register_date,
            )
        )

    async def create_user(self, user: UserCreate) -> UserCreateResponse:
        if await self.crud.get_by_user_id(user.user_id):
            raise UserAlradyExistsByUserID(user_id=user.user_id)

        hashed_password = hash_password(user.user_pw)
        user_data = user.model_dump(exclude={'user_pw'})

        return await self.crud.set_user(user_data=user_data, hashed_pw=hashed_password)

    async def update_user(self, user: UserUpdate, current_user: User):
        cur_user = await self.crud.get_by_user_id(current_user.user_id)

        if not cur_user:
            raise UserNotFound()

        update_data = user.model_dump(exclude_unset=True)

        return await self.crud.update_user(update_data=update_data, cur_user=cur_user)

    async def delete_user(self, current_user: User):
        return await self.crud.delete_user(user_id=current_user.user_id)

    async def register_re_password(self, user_id: str, user_pw: str):
        cur_user = await self.crud.get_by_user_id(user_id=user_id)
        if not cur_user:
            raise UserNotFound()
        return await self.crud.re_password_edit(user=cur_user, user_pw=user_pw)

    async def register_re_password_by_email(self, email: str, user_pw: str):
        cur_user = await self.crud.get_by_email(email=email)
        if not cur_user:
            raise UserNotFound()
        return await self.crud.re_password_edit(user=cur_user, user_pw=user_pw)