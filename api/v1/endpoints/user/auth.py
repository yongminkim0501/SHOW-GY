from fastapi import APIRouter, status, HTTPException, Depends

from api.v1.depends import get_user_crud, get_current_user
from service.user.user_service import UserCRUD
from service.jwt.token_generate import refresh_access_token_generate
from schemas.schema import UserLogin, UserLoginResponse, UserLogout, RefreshTokenRequest

router = APIRouter(tags=["인증"])
@router.post("/auth/refresh",status_code=status.HTTP_200_OK)
async def refresh_access_token(request: RefreshTokenRequest):
    return refresh_access_token_generate(token = request.refresh_token)

@router.post("/auth/login", response_model = UserLoginResponse, status_code=status.HTTP_200_OK)
async def login_user(user: UserLogin, user_crud: UserCRUD = Depends(get_user_crud)):
    return user_crud.login_user(user_id = user.user_id, user_pw = user.user_pw)

@router.post("/auth/logout", status_code=status.HTTP_200_OK)
async def logout_user(user: UserLogout, user_crud: UserCRUD = Depends(get_user_crud), current_user = Depends(get_current_user)):
    return user_crud.user_logout(token=user.token, current_user = current_user)