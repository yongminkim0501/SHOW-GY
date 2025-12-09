from schemas.schema import Ban_List_Response, Ban_type
from core.interface import AbstractLLMRepository

class LLM_repository(AbstractLLMRepository):
    def __init__(self, db):
        self.db = db

    def get_ban_list(self, user_name: str)->Ban_List_Response:
        # 실제 밴 리스트를 갖고 오게 되며, Ban_word인지 Ban_context인지에 대한 저장 분리 필요
        bans_list = ["금지어1","금지어2","금지어3"]

        return Ban_List_Response(
            type = Ban_type.WORD,
            bans_list = bans_list
        )