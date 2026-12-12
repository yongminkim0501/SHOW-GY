from fastapi import APIRouter, Depends, status, Response, Cookie
from fastapi.security import OAuth2PasswordRequestForm

from api.v1.depends import (
    get_current_user,
    get_JwtAuthService,
    get_mail_service,
    get_not_login_mail_service,
    get_not_login_user_service,
    get_team_service,
    get_user_service,
)
from models import User
from schemas import (
    EmailGenerateResponse,
    EmailRequest,
    EmailVerification,
    EmailVerificationResponse,
    FirstVerificationEmailRequest,
    IdVerificationRequest,
    OnlyEmailMatchResponse,
    OnlyEmailRequest,
    RefreshAccessTokenResponse,
    TeamGenerate,
    TeamGenerateResponse,
    TeamParticipate,
    TeamParticipateResponse,
    UserIDCheckResponse,
    UserLoginResponse,
    UserLogoutResponse,
    TeamMemberEditResponse,
    TeamUserQuitResponse,
    TeamEdit
)
from service.jwt.token_service import JwtAuthService
from service.oauth.mail_service import MailService
from service.team.team_service import TeamService
from service.user.user_service import UserService

router = APIRouter()

@router.post("/checking_user_id", response_model=UserIDCheckResponse, status_code=status.HTTP_200_OK)
async def check_user_id(
    id_verification_form: IdVerificationRequest,
    user_service: UserService = Depends(get_not_login_user_service)
):
    return await user_service.check_id(user_id=id_verification_form.user_id)

@router.post("/refresh", response_model=RefreshAccessTokenResponse, status_code=status.HTTP_200_OK)
async def refresh_access_token(
    response: Response,
    refresh_token: str|None = Cookie(None),
    jwt_service: JwtAuthService = Depends(get_JwtAuthService)
):
    return await jwt_service.refresh_access_token(response = response,token=refresh_token)

@router.post("/login", response_model=UserLoginResponse, status_code=status.HTTP_200_OK)
async def login_user(
    response: Response,
    data_form: OAuth2PasswordRequestForm = Depends(),
    user_service: UserService = Depends(get_user_service)
):
    return await user_service.login_user(response = response, user_id=data_form.username, user_pw=data_form.password)

@router.post("/logout", response_model=UserLogoutResponse, status_code=status.HTTP_200_OK)
async def logout_user(
    response: Response,
    access_token: str | None = Cookie(None),
    jwt_service: JwtAuthService = Depends(get_JwtAuthService)
):
    return await jwt_service.logout(response = response,token=access_token)

@router.post("/email", response_model=EmailGenerateResponse, status_code=status.HTTP_200_OK)
async def request_email(
    email_data: EmailRequest,
    email_service: MailService = Depends(get_mail_service)
):
    return await email_service.mail_generate(
        type=email_data.type,
        email=email_data.email,
        user_id=email_data.user_id
    )

@router.post("/email/verify", response_model=EmailVerificationResponse, status_code=status.HTTP_200_OK)
async def verify_email(
    verification_email: EmailVerification,
    email_service: MailService = Depends(get_mail_service)
):
    return await email_service.match_email(code=verification_email.code, email=verification_email.email)

@router.post("/team", response_model=TeamGenerateResponse, status_code=status.HTTP_200_OK)
async def generate_team(
    team: TeamGenerate,
    team_service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user)
):
    return await team_service.generate_team_code(team_name=team.team_name, user_id=current_user.user_id)

@router.post("/team/participation", response_model=TeamParticipateResponse, status_code=status.HTTP_200_OK)
async def participate_team(
    team: TeamParticipate,
    team_service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user)
):
    return await team_service.participate_team_by_team_code(
        team_code=team.team_code,
        user_id=current_user.user_id
    )

@router.delete("/team/{team_code}/quit", response_model=TeamUserQuitResponse, status_code = status.HTTP_200_OK)
async def quit_team(
        team_code:str,
        team_service: TeamService = Depends(get_team_service),
        current_user: User = Depends(get_current_user)
):
    return await team_service.quit_user(
        team_code = team_code,
        user_id = current_user.user_id
    )

@router.patch("/team", response_model=TeamMemberEditResponse, status_code = status.HTTP_200_OK)
async def edit_team_member(
        team: TeamEdit,
        team_service: TeamService = Depends(get_team_service),
        current_user: User = Depends(get_current_user)
):#-> 팀장이 선택하는 부분
    return await team_service.member_edit(
        team_code = team.team_code,
        delete_member = team.delete_member,
        user_id = current_user.user_id
    )

# ── 팀 멤버 / 가입 신청 워크플로우 ──

@router.get("/team/{team_code}/members", status_code=status.HTTP_200_OK)
async def list_team_members(
    team_code: str,
    team_service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
):
    """팀 멤버 목록 — 본인이 속한 팀만 조회 가능."""
    data = await team_service.list_team_members(
        team_code=team_code, requester_id=current_user.user_id
    )
    return {"status": "success", "data": data}


@router.get("/team/{team_code}/join-requests", status_code=status.HTTP_200_OK)
async def list_join_requests(
    team_code: str,
    team_service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
):
    """대기 중인 가입 신청 — 리더만 조회."""
    data = await team_service.list_pending_requests(
        team_code=team_code, requester_id=current_user.user_id
    )
    return {"status": "success", "data": data}


@router.get("/team/join-requests/pending-counts", status_code=status.HTTP_200_OK)
async def my_pending_request_counts(
    team_service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
):
    """본인이 리더인 팀들의 대기 요청 수 맵. 프론트 카드 배지용."""
    counts = await team_service.get_my_leader_pending_counts(requester_id=current_user.user_id)
    return {"status": "success", "data": counts}


@router.patch("/team/{team_code}/join-requests/{user_id}/approve", status_code=status.HTTP_200_OK)
async def approve_join_request(
    team_code: str,
    user_id: str,
    team_service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
):
    """가입 신청 승인 — 리더만. UserTeam 등록 + 디렉토리 생성."""
    await team_service.resolve_join_request(
        team_code=team_code,
        target_user_id=user_id,
        requester_id=current_user.user_id,
        approve=True,
    )
    return {"status": "success", "message": "가입을 승인했습니다."}


@router.delete("/team/{team_code}/join-requests/{user_id}", status_code=status.HTTP_200_OK)
async def reject_join_request(
    team_code: str,
    user_id: str,
    team_service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
):
    """가입 신청 거절 — 리더만. 신청은 'rejected' 상태로 이력 보관."""
    await team_service.resolve_join_request(
        team_code=team_code,
        target_user_id=user_id,
        requester_id=current_user.user_id,
        approve=False,
    )
    return {"status": "success", "message": "가입 신청을 거절했습니다."}

@router.post("/first_email", response_model=OnlyEmailMatchResponse, status_code=status.HTTP_200_OK)
async def verify_first_email(
    email_data: FirstVerificationEmailRequest,
    email_service: MailService = Depends(get_not_login_mail_service)
):
    return await email_service.not_login_match_email(email=email_data.email, code=email_data.code)

@router.post("/generate_first_email", response_model=EmailGenerateResponse, status_code=status.HTTP_200_OK)
async def generate_first_email(
    email_data: OnlyEmailRequest,
    email_service: MailService = Depends(get_not_login_mail_service)
):
    return await email_service.not_login_generation_email(email=email_data.email)