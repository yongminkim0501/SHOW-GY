from fastapi import APIRouter, status, Depends
from models import User

from api.v1.depends import get_db, get_current_user, get_ban_service
from schemas.user_schema import *
from service.document.ban_service import BanService

router = APIRouter(tags=["밴"])

@router.post("/auth/team", response_model = TeamGenerateResponse,status_code = status.HTTP_200_OK)
async def generate_team(team: TeamGenerate,  team_service: TeamService = Depends(get_team_service), current_user: User = Depends(get_current_user)):
    return team_service.generate_team_code(team_name = team.team_name, user_id = current_user.user_id)

@router.post("/ban/ban_word", response_model = BanGenerateResponse, status_code = status.HTTP_200_OK)
async def create_ban_list_word(request: create_ban_list_request, ban_service:BanService = Depends(get_ban_service),current_user: User = Depends(get_current_user)):
    return

@router.patch("/ban/ban_word", response_model = BanUpdateResponse, status_code = status.HTTP_200_OK)
async def patch_ban_list_word(request: patch_ban_list_request, ban_service:BanService = Depends(get_ban_service) ,current_user: User = Depends(get_current_user)):
    return