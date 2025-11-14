from fastapi import APIRouter, status, Depends

from api.v1.depends import get_user_crud
from service.user.user_service import UserCRUD
from schemas.schema import UserCreate, UserResponse, UserLogin, UserLoginResponse

router = APIRouter(tags=["사용자"])

@router.post("/user", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate, user_crud: UserCRUD = Depends(get_user_crud)):
    return user_crud.create_user(user)

@router.post("/user/login", response_model = UserLoginResponse, status_code=status.HTTP_200_OK)
async def login_user(user: UserLogin, user_crud: UserCRUD = Depends(get_user_crud)):
    return user_crud.login_user(user_id = user.user_id, user_pw = user.user_pw)

@router.post("/user/logout")
async def logout_user():
    # 로그아웃 코드 구현 예정
    return 0