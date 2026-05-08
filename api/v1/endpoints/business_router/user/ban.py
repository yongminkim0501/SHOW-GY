from fastapi import APIRouter, Depends, status

from api.v1.depends import get_ban_service, get_current_user
from models import User
from schemas.ban_schema import (
    BanGenerateResponse,
    BanInsertionResponse,
    BanWordUpdateResponse,
    CreateBanListRequest,
    InsertionBanWordRequest,
    PatchBanListRequest,
)
from service.document.ban_service import BanService

router = APIRouter()

@router.post("/ban_word_list", response_model=BanGenerateResponse, status_code=status.HTTP_200_OK)
async def create_ban_list_word(
    request: CreateBanListRequest,
    ban_service: BanService = Depends(get_ban_service),
    current_user: User = Depends(get_current_user)
):
    return await ban_service.create_ban_list(request=request, user=current_user)

@router.patch("/ban_word/list", response_model = BanWordUpdateResponse, status_code = status.HTTP_200_OK)
async def patch_ban_list_word(request: PatchBanListRequest, ban_service:BanService = Depends(get_ban_service) ,current_user: User = Depends(get_current_user)):
    return await ban_service.update_ban_word(request = request, user = current_user)

@router.post("/ban_word_list/ban_word", response_model=BanInsertionResponse, status_code=status.HTTP_200_OK)
async def insertion_ban_word(
    request: InsertionBanWordRequest,
    ban_service: BanService = Depends(get_ban_service),
    current_user: User = Depends(get_current_user)
):
    return await ban_service.insertion_ban_word(request=request, user=current_user)