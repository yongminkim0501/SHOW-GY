from fastapi import APIRouter, status, Depends

from api.v1.depends import get_user_service, get_team_service, get_mail_service, get_current_user, get_JwtAuthService, oauth2_scheme
from service.jwt.token_service import JwtAuthService
from service.oauth.mail_service import MailService
from service.user.user_service import UserService
from service.user.team_service import TeamService
from schemas.schema import UserLogin, UserLoginResponse, EmailRequest, EmailVerification, UserCurrentResponse

router = APIRouter(tags=["인증"])
@router.post("/auth/refresh",status_code=status.HTTP_200_OK)
async def refresh_access_token(token: str = Depends(oauth2_scheme), jwt_service: JwtAuthService = Depends(get_JwtAuthService)):
    return jwt_service.refresh_acceess_token(token = token)

@router.post("/auth/login", response_model = UserLoginResponse, status_code=status.HTTP_200_OK)
async def login_user(user: UserLogin, user_service: UserService = Depends(get_user_service)):
    return user_service.login_user(user_id = user.user_id, user_pw = user.user_pw)

@router.post("/auth/logout", status_code=status.HTTP_200_OK)
async def logout_user(user: UserLogout, user_service: UserService = Depends(get_user_service), current_user: UserCurrentResponse = Depends(get_current_user)):
    return user_service.logout_user(token=user.token, current_user = current_user)

@router.post("/auth/email", status_code = status.HTTP_200_OK)
async def request_email(email_data : EmailRequest, email_service: MailService = Depends(get_mail_service)):
    return email_service.mail_generate(type = email_data.type, email = email_data.email, user_id = email_data.user_id)

@router.post("/auth/email/verify", status_code = status.HTTP_200_OK)
async def verify_email(verification_email: EmailVerification, email_service: MailService = Depends(get_mail_service)):
    return email_service.match_email(code = verification_email.code, email = verification_email.email)

@router.post("/auth/team", status_code = status.HTTP_200_OK)
async def generate_team(team_name: str,  team_service: TeamService = Depends(get_team_service), current_user: UserCurrentResponse = Depends(get_current_user)):
    return team_service.generate_team_code(team_name = team_name, user_id = current_user.user_id) # user_id에 관련한 부분 빠짐, 두 엔드포인트 전부

@router.post("/auth/team/participation", status_code = status.HTTP_200_OK)
async def participate_team(team_code: str, team_service: TeamService = Depends(),current_user: UserCurrentResponse = Depends(get_current_user)):
    return team_service.participate_team_by_team_code(team_code = team_code, user_id = current_user.user_id)