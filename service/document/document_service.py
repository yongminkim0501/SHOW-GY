from pathlib import Path
from typing import Any

from core.exceptions import DocumentAccessDenied, DocumentPathError
from schemas import DocumentTrashResponse, RecentDocumentResponse, GetTrashResponse, DeleteResponse, DocumentDataSchema, \
    GetAllDocumentResponse
from core.document_path import move_file_to_user_trash, create_user_directory

from .document_converter import markdown_to_html, html_to_delta, delta_to_html

def _team_ids_from_file_paths(file_paths: list[str]) -> set[str]:
    """DB file_path 형식(…/teams/{team_id}/pending|published/…)에서 team_id 목록 추출."""
    team_ids: set[str] = set()
    for path in file_paths:
        if not path or "teams/" not in path:
            continue
        parts = path.split("teams/", 1)[1].split("/")
        if parts:
            team_ids.add(parts[0])
    return team_ids


class DocumentService:
    def __init__(self, repo):
        self.repo = repo

    async def get_all_list(self, user_id: str)->GetAllDocumentResponse:
        try:
            list_data:list[DocumentDataSchema] = await self.repo.get_all_document_list(user_id=user_id)

            return GetAllDocumentResponse(
                status = "success",
                data = list_data
            )
        except Exception:
            raise

    async def delete_document_in_trash(self, user_id: str, document_id: list[str])->DeleteResponse:
        try:
            check = await self.repo.delete_document_in_trash(user_id = user_id, list_document_id = document_id)
            if check : return DeleteResponse(status="Success", message= "삭제에 성공하였습니다.")
            return DeleteResponse(status="False", message="삭제에 실패하였습니다.")
        except Exception:
            raise

    async def get_trash_list(self, user_id: str)-> GetTrashResponse | Any:
        try:
            data_list : list[DocumentDataSchema] = await self.repo.get_trash_file_path(user_id = user_id)
            return GetTrashResponse(
                status = "Success",
                data = data_list
            )

        except Exception:
            raise

    async def get_recent_list(self, user_id: str) -> RecentDocumentResponse | Any:
        """최신 문서함 목록 조회 + 해당 유저의 팀별 실제 폴더(members/{user_id}/drafts, trash) 보장."""
        try:
            result_list = await self.repo.get_recent_list_by_user_id(user_id=user_id)
            file_paths = [item.file_path for item in result_list if getattr(item, "file_path", None)]
            for team_id in _team_ids_from_file_paths(file_paths):
                try:
                    create_user_directory(team_id=team_id, user_id=user_id)
                except Exception:
                    pass
            return RecentDocumentResponse(status="success", data=result_list)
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
                raise DocumentAccessDenied()

            file_team_info = await self.repo.get_file_path_and_team_id(document_id=doc_id)
            if not file_team_info:
                raise DocumentPathError(detail="문서 경로 또는 팀 정보를 찾을 수 없습니다.")
            file_path, team_id = file_team_info
            new_trash_path = move_file_to_user_trash(source_path=file_path, team_id=team_id, user_id=user_id)
            await self.repo.update_document_path(document_id=doc_id, new_path=new_trash_path)
            await self.repo.register_trash_document(user_id=user_id, document_id=doc_id)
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

    async def convert_delta_to_html(self, delta: dict) -> str:
        """Quill Delta → HTML 변환 (AI 파이프라인 입력용)."""
        return delta_to_html(delta)

    # Markdown -> HTML 개별 처리
    async def convert_md_to_html(self, md_text: str) -> str:
        return markdown_to_html(md_text)

    # HTML -> Delta 개별 처리
    async def convert_html_to_delta(self, html_text: str) -> dict:
        return html_to_delta(html_text)

    # 전체 변환 파이프라인
    async def transform_markdown_to_quill(self, md_text: str) -> dict:
        html_content = await self.convert_md_to_html(md_text)
        return await self.convert_html_to_delta(html_content)