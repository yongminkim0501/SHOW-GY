from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from fastapi.responses import FileResponse

from api.v1.depends import get_current_user, get_mail_crud, get_user_service, get_team_service
from core.profile_path import BASE_DIR as IMAGE_BASE_DIR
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

# [DEPRECATED 2026-05-28] /profile_image_blob 으로 대체됨 — binary 직접 반환이라 path 노출/캐시 문제 없음.
# 프론트는 더 이상 호출하지 않음. 외부 호환 필요 없으면 다음 릴리스에 삭제.
# @router.get("/profile_image/{profile_image_path}", response_model=GetProfileImageResponse)
# async def get_user_profile_image(
#     profile_image_path: str,
#     user: User = Depends(get_current_user),
#     user_service : UserService = Depends(get_user_service)
# ):
#     '''유저 프로필 조회 시, call 할 함수 (저장된 이미지 호출 용)'''
#     _ = profile_image_path
#     return await user_service.get_profile_image(user_id = user.user_id)

@router.get("/profile_image_blob")
async def get_user_profile_image_blob(
    user: User = Depends(get_current_user),
    user_service: UserService = Depends(get_user_service),
):
    """본인 프로필 이미지를 binary로 직접 반환. 인증 쿠키 필수, path traversal 방어."""
    resp = await user_service.get_profile_image(user_id=user.user_id)
    raw_path = getattr(resp, "profile_path", None)
    if not raw_path:
        raise HTTPException(status_code=404, detail="프로필 이미지가 없습니다.")
    try:
        resolved = Path(raw_path).resolve()
        resolved.relative_to(IMAGE_BASE_DIR.resolve())
    except (ValueError, OSError):
        raise HTTPException(status_code=403, detail="허용되지 않은 경로입니다.")
    if not resolved.exists():
        raise HTTPException(status_code=404, detail="파일이 존재하지 않습니다.")
    return FileResponse(str(resolved), headers={"Cache-Control": "no-store"})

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
    return await user_crud.register_re_password_by_email(email=email, user_pw=re_form.user_pw)