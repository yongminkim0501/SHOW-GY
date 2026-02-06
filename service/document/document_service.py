from service.redis.redis_service import RedisClient

from schemas import DocumentTrashResponse
from core.document_path import move_published_to_trash

class DocumentService:
    def __init__(self, repo):
        self.repo = repo

    async def parse_to_json_list(self, document_html: str):
        soup_object = await self.repo.get_soup_object(html = document_html)
        block_list = await self.repo.formal_parse(element = soup_object)
        return block_list

    async def move_to_trash(self, document_id:str, user_id:str)->DocumentTrashResponse:
        try:
            check = await self.repo.check_document_writer(user_id = user_id, document_id = document_id)
            if not check:
                # 예외 발생,
                raise

            file_path, team_id = await self.repo.get_file_path_and_team_id(document_id = document_id)
            move_published_to_trash(team_id = team_id, user_id=user_id, file_name = file_path)
            data = await self.repo.update_document_status(document_id = document_id)
            return DocumentTrashResponse(
                document_id = data.id
            )

        except Exception:
            raise

    async def start_editing(self, document_id: str, user_id: str) -> None:
        """문서 편집 시작: status를 editing으로 변경."""
        doc_id = int(document_id)
        await self.repo.set_document_workflow_status(doc_id, "editing")

    async def release_editing(self, document_id: str, user_id: str, new_status: str) -> None:
        """편집 해제: status를 pending 또는 approved로 복구."""
        doc_id = int(document_id)
        await self.repo.set_document_workflow_status(doc_id, new_status)