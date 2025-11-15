from fastapi import APIRouter, status, Depends

from api.v1.depends import get_user_crud, get_current_user
from service.user.user_service import UserCRUD
from schemas.schema import UserCreate, UserResponse, UserUpdate

router = APIRouter(tags=["사용자"])

@router.post("/user", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate, user_crud: UserCRUD = Depends(get_user_crud)):
    return user_crud.create_user(user)

@router.patch("/user/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def update_user(user: UserUpdate, user_crud: UserCRUD = Depends(get_user_crud), current_user: dict = Depends(get_current_user)):
    return user_crud.update_user(user, current_user)
