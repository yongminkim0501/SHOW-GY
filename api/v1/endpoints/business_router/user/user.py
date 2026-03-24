from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File

from api.v1.depends import get_current_user, get_mail_crud, get_user_service, get_team_service
from models import User
from schemas import (
    UserMeResponse,
    UserCreate,
    UserCreateResponse,
    UserDeleteResponse,
    UserRePassword,
    UserRePasswordRequest,
    UserUpdate,
    UserUpdateResponse,
    UserTeamResponse,
    TempProfileImageResponse,
    SaveProfileImageResponse,
    GetProfileImageResponse
)
from service.oauth.mail_redis_repository import MailCRUD
from service.team.team_service import TeamService
from service.user.user_service import UserService

router = APIRouter()

@router.get("/me", response_model = UserMeResponse)
async def get_user_data(
    user:User = Depends(get_current_user),
    user_service: UserService = Depends(get_user_service)
):
    return await user_service.get_user_data(user.user_id)

@router.post("/temp_profile", response_model=TempProfileImageResponse)
async def temp_profile(
    temp_name: str,
    file_content: UploadFile = File(...),
    user: User = Depends(get_current_user), # 사용하지는 않지만 보안 용도
    user_service : UserService = Depends(get_user_service)
):
    '''
    프로필 사진 임시 적용 시, 주소 리턴
    '''
    return await user_service.temp_profile(file_content = file_content, temp_name=temp_name)

@router.post("/profile_image", response_model=SaveProfileImageResponse)
async def user_profile_image(
    file_name: str,
    before_file_path: str | None = None,
    temp_file_path: str | None = None,
    file_content: UploadFile = File(...),
    user: User = Depends(get_current_user),
    user_service : UserService = Depends(get_user_service)
):
    '''
    프로필 사진 저장
    '''
    return await user_service.save_profile_image(
        file_content=file_content,
        user_id=user.user_id,
        file_name=file_name,
        before_file_path=before_file_path,
        temp_file_path=temp_file_path,
    )

@router.get("/profile_image/{profile_image_path}", response_model=GetProfileImageResponse)
async def get_user_profile_image(
    profile_image_path: str,
    user: User = Depends(get_current_user),
    user_service : UserService = Depends(get_user_service)
):
    '''
    유저 프로필 조회 시, call 할 함수 (저장된 이미지 호출 용)
    '''
    _ = profile_image_path
    return await user_service.get_profile_image(user_id = user.user_id)

@router.get("/team", response_model=UserTeamResponse)
async def all_team_list(
        user: User = Depends(get_current_user),
        team_service: TeamService = Depends(get_team_service)
):
    return await team_service.get_all_team_name_by_user_id(user_id = user.user_id)

@router.post("/", response_model=UserCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    user: UserCreate,
    user_crud: UserService = Depends(get_user_service)
):
    return await user_crud.create_user(user)

@router.patch("/me", response_model=UserUpdateResponse, status_code=status.HTTP_200_OK)
async def update_user(
    user: UserUpdate,
    user_crud: UserService = Depends(get_user_service),
    current_user: User = Depends(get_current_user)
):
    return await user_crud.update_user(user, current_user)

@router.delete("/me", response_model=UserDeleteResponse, status_code=status.HTTP_200_OK)
async def delete_user(
    user_crud: UserService = Depends(get_user_service),
    current_user: User = Depends(get_current_user)
):
    return await user_crud.delete_user(current_user)

@router.post("/re-password", response_model=UserRePassword, status_code=status.HTTP_200_OK)
async def re_password(
    re_form: UserRePasswordRequest,
    user_crud: UserService = Depends(get_user_service),
    mail_crud: MailCRUD = Depends(get_mail_crud),
):
    email = await mail_crud.verify_reset_token(re_form.reset_token)
    if not email:
        raise HTTPException(status_code=401, detail="유효하지 않거나 만료된 토큰입니다.")
    return await user_crud.register_re_password(user_id=re_form.user_id, user_pw=re_form.user_pw)