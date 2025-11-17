from fastapi import APIRouter, status, Depends

from api.v1.depends import get_user_crud, get_current_user
from service.user.user_service import UserCRUD
from service.jwt.token_generate import refresh_access_token_generate
from service.oauth.auth_email import type_email
from schemas.schema import UserLogin, UserLoginResponse, UserLogout, RefreshTokenRequest, EmailRequest

router = APIRouter(tags=["인증"])
@router.post("/auth/refresh",status_code=status.HTTP_200_OK)
async def refresh_access_token(request: RefreshTokenRequest):
    return refresh_access_token_generate(token = request.token)

@router.post("/auth/login", response_model = UserLoginResponse, status_code=status.HTTP_200_OK)
async def login_user(user: UserLogin, user_crud: UserCRUD = Depends(get_user_crud)):
    return user_crud.login_user(user_id = user.user_id, user_pw = user.user_pw)

@router.post("/auth/logout", status_code=status.HTTP_200_OK)
async def logout_user(user: UserLogout, user_crud: UserCRUD = Depends(get_user_crud), current_user = Depends(get_current_user)):
    return user_crud.logout_user(token=user.token, current_user = current_user)

@router.post("/auth/email", status_code = status.HTTP_200_OK)
async def request_email(email_data : EmailRequest):
    # 3곳에서 쓰일 예정, 1번 : 회원가입, 2번 아이디 찾기, 3번 비밀번호 찾기
    # 공통점 : 일단 셋다 jwt 토큰 인증은 필요하지 않음
    # 차이점 : 1번, 2번 -> (이메일 -> 인증번호), 3번 -> (아이디 - 이메일 -> 인증번호)
    # 호출 시, 비밀번호 찾기만 분리해서 호출 함수를 다르게 하면 됨
    return type_email(type = email_data.type, email = email_data.email, user_id = email_data.user_id)