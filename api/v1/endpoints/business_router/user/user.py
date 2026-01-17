from fastapi import APIRouter, status, Depends

from api.v1.depends import get_user_service, get_current_user
from schemas import UserCreate, UserUpdate, UserDeleteResponse, UserCreateResponse, UserUpdateResponse, UserRePassword, UserRePasswordRequest
from service.user.user_service import UserService
from models import User

router = APIRouter(tags=["사용자"])

@router.post("/user", response_model=UserCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    user: UserCreate,
    user_crud: UserService = Depends(get_user_service)
):
    return await user_crud.create_user(user)

@router.patch("/user/me", response_model=UserUpdateResponse, status_code=status.HTTP_200_OK)
async def update_user(
    user: UserUpdate,
    user_crud: UserService = Depends(get_user_service),
    current_user: User = Depends(get_current_user)
):
    return await user_crud.update_user(user, current_user)

@router.delete("/user/me", response_model=UserDeleteResponse, status_code=status.HTTP_200_OK)
async def delete_user(
    user_crud: UserService = Depends(get_user_service),
    current_user: User = Depends(get_current_user)
):
    return await user_crud.delete_user(current_user)

@router.post("/user/re-password", response_model=UserRePassword, status_code=status.HTTP_200_OK)
async def re_password(
    re_form: UserRePasswordRequest,
    user_crud: UserService = Depends(get_user_service)
):
    return await user_crud.register_re_password(user_id=re_form.user_id, user_pw=re_form.user_pw)