from pathlib import Path

from schemas import DocumentTrashResponse, RecentDocumentResponse
from core.document_path import move_published_to_trash

class DocumentService:
    def __init__(self, repo):
        self.repo = repo

    async def get_recent_list(self, user_id: str) -> RecentDocumentResponse | any:
        try:
            result_list = await self.repo.get_recent_list_by_user_id(user_id = user_id)
            return RecentDocumentResponse(
                status = "success",
                data = result_list
            )
        except Exception:
            raise


    async def parse_to_json_list(self, document_html: str):
        soup_object = await self.repo.get_soup_object(html_input=document_html)
        block_list = await self.repo.formal_parse(element = soup_object)
        return block_list

    async def move_to_trash(self, document_id: str, user_id: str) -> DocumentTrashResponse:
        """문서 휴지통 이동. 경로/API에서는 document_id(str), 내부는 Document.id(int)로 통일."""
        doc_id = int(document_id)
        try:
            check = await self.repo.check_document_writer(user_id=user_id, document_id=doc_id)
            if not check:
                raise

            file_path, team_id = await self.repo.get_file_path_and_team_id(document_id=doc_id)
            file_name = Path(file_path).name
            move_published_to_trash(team_id=team_id, user_id=user_id, file_name=file_name)
            await self.repo.update_document_status(document_id=doc_id)
            return DocumentTrashResponse(document_id=document_id)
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