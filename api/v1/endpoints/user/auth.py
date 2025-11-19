from fastapi import APIRouter, status, Depends

from api.v1.depends import get_user_crud, get_current_user
from service.user.user_service import UserCRUD
from service.jwt.token_generate import refresh_access_token_generate
from service.oauth.auth_email import mail_generate, match_email
from schemas.schema import UserLogin, UserLoginResponse, UserLogout, RefreshTokenRequest, EmailRequest, \
    EmailVerification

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
async def request_email(email_data : EmailRequest, db: UserCRUD = Depends(get_user_crud)):
    return mail_generate(type = email_data.type, email = email_data.email, user_id = email_data.user_id, db = db)

@router.post("/auth/email/verify", status_code = status.HTTP_200_OK)
async def verify_email(verification_email: EmailVerification):
    return match_email(code = verification_email.code, email = verification_email.email)

@router.post("/auth/team", status_code = status.HTTP_200_OK)
async def generate_team(team_name: str, current_user = Depends(get_current_user), db: UserCRUD = Depends(get_user_crud)):
    return db.generate_team_code(team_name = team_name, user_id = current_user.user_id)

@router.post("/auth/team/participation", status_code = status.HTTP_200_OK)
async def participate_team(team_code: str, current_user = Depends(get_current_user), db: UserCRUD = Depends(get_user_crud)):
    # 팀 코드 입력 -> 팀 코드를 통하여 팀 실제 존재하는지 확인 -> 존재하지 않는다면 존재하지 않는 팀입니다 출력 / 존재한다면 -> 참가
    return db.participate_team_by_team_code(team_code = team_code, user_id = current_user.user_id)