from typing import Any

from core.exceptions import NotMatchTeamLeader
from schemas.ban_schema import (
    BanContextUpdateResponse,
    BanGenerateResponse,
    BanInsertionResponse,
    BanWordUpdateResponse,
    CreateBanListRequest,
    InsertionBanWordRequest,
    PatchBanListRequest,
)
from service.document.repo.ban_repo import BanRepository
from models import User

class BanService:
    def __init__(self, ban_repo: BanRepository):
        self.ban_repo = ban_repo

    async def create_ban_list(self, request: CreateBanListRequest, user: User) -> BanGenerateResponse | Any:
        if await self.ban_repo.check_team_leader(user_id=user.user_id):
            if len(request.ban_word_list) != 0:
                ban_word_list = request.ban_word_list
                await self.ban_repo.create_banlist_word(ban_word_list=ban_word_list, user_id=user.user_id)
            else:
                ban_word_list = []
            
            if len(request.ban_context) != 0: # ban_context_list 오타 수정됨
                ban_context = request.ban_context
                await self.ban_repo.create_banlist_context(ban_context=ban_context, user_id=user.user_id)
            else:
                ban_context = ""
            return BanGenerateResponse(success=True, ban_list=ban_word_list, ban_context=ban_context)
        raise NotMatchTeamLeader()

    async def insertion_ban_word(self, request: InsertionBanWordRequest, user) -> BanInsertionResponse | Any:
        if await self.ban_repo.check_team_leader(user_id=user.user_id):
            update_ban_word_list = await self.ban_repo.insert_ban_word(approver_id=user.user_id, new_words=request.ban_word_list)
            return BanInsertionResponse(success=True, ban_word_list=update_ban_word_list.ban_word_list)
        else:
            raise NotMatchTeamLeader()

    async def update_ban_context(self, user: User, ban_context: str) -> BanContextUpdateResponse | Any:
        if await self.ban_repo.check_team_leader(user_id=user.user_id):
            updated_data = await self.ban_repo.update_ban_context(approver_id=user.user_id, ban_context=ban_context)
            return BanContextUpdateResponse(
                success=True,
                update_ban_context=updated_data.ban_context
            )
        else:
            raise NotMatchTeamLeader()

    async def update_ban_word(self, request: PatchBanListRequest, user: User) -> BanWordUpdateResponse | Any:
        if await self.ban_repo.check_team_leader(user_id=user.user_id):
            updated_data = await self.ban_repo.update_ban_word(approver_id=user.user_id, ban_word=request.ban_word_list)
            return BanWordUpdateResponse(
                success=True,
                update_ban_word=updated_data.ban_word_list
            )
        else:
            raise NotMatchTeamLeader()