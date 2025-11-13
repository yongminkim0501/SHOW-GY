from fastapi import APIRouter, status, Depends

from api.v1.depends import get_user_crud
from service.User.user_service import UserCRUD
from schemas.schema import UserCreate, UserResponse

router = APIRouter(tags=["사용자"])

@router.post("/user", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate, user_crud: UserCRUD = Depends(get_user_crud)):
    created_user = user_crud.create_user(user)
    return created_user
