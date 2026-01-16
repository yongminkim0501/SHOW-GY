from service.document.ban_repo import BanRepository
from service.user.user_repository import UserCRUD


class BanService:
    def __init__(self, user_crud: UserCRUD, ban_repo: BanRepository):
        self.user_crud = user_crud
        self.ban_repo = ban_repo
