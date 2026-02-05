from service.redis.redis_service import RedisClient
from schemas import DocumentTrashResponse

class DocumentService:
    def __init__(self, repo):
        self.repo = repo

    async def parse_to_json_list(self, document_html: str):
        soup_object = await self.repo.get_soup_object(html = document_html)
        block_list = await self.repo.formal_parse(element = soup_object)
        return block_list

    async def move_to_trash(self, document_id:str, user_id:str)->DocumentTrashResponse:
        try:
            data = await self.repo.update_document_status(document_id = document_id)

            return DocumentTrashResponse(
                document_id = data.id
            )

        except Exception:
            raise