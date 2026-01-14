from fastapi import APIRouter, status

from api.v1.depends import get_db, get_current_user
from schemas.user_schema import *

router = APIRouter(tags=["밴"])

@router.post("/ban/ban_word", response_model = bool, status_code = status.HTTP_200_OK)
async def create_ban_list_word(request: create_ban_list_request,):
    return True

@router.patch("/ban/ban_word", response_model = bool, status_code = status.HTTP_200_OK)
async def patch_ban_list_word(request: patch_ban_list_request,):