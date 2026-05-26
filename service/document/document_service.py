from pathlib import Path
from typing import Any

from core.exceptions import DocumentAccessDenied, DocumentPathError
from schemas import DocumentTrashResponse, RecentDocumentResponse, GetTrashResponse, DeleteResponse, DocumentDataSchema, \
    GetAllDocumentResponse
from core.document_path import move_file_to_user_trash, restore_file_from_user_trash, create_user_directory, copy_file_to_user_drafts

from .document_converter import markdown_to_html, html_to_delta, delta_to_html
from .preference_service import format_style_profile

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
        check = await self.repo.check_document_writer(user_id=user_id, document_id=doc_id)
        if not check:
            raise DocumentAccessDenied()

        file_team_info = await self.repo.get_file_path_and_team_id(document_id=doc_id)
        if not file_team_info:
            raise DocumentPathError(detail="문서 경로 또는 팀 정보를 찾을 수 없습니다.")
        file_path, team_id = file_team_info

        # 1. 파일 이동
        new_trash_path = move_file_to_user_trash(
            source_path=file_path, team_id=team_id, user_id=user_id
        )

        # 2. DB 단일 트랜잭션 (file_path + is_delete + AllTrashDocument). 실패 시 파일 원상 복구
        try:
            await self.repo.move_to_trash_atomic(
                user_id=user_id, document_id=doc_id, new_path=new_trash_path
            )
        except Exception:
            try:
                from shutil import move as _move
                _move(new_trash_path, file_path)
            except Exception:
                pass
            raise

        return DocumentTrashResponse(document_id=document_id)

    async def get_style_profile_by_document(self, document_id: int) -> str | None:
        """document_id로 승인자의 누적 스타일 가이드(자연어) 반환."""
        approver_id = await self.repo.get_approver_id_by_document(document_id=document_id)
        if not approver_id:
            return None
        accumulated = await self.repo.get_approver_preference(approver_id=approver_id)
        if not accumulated:
            return None
        return format_style_profile(accumulated)

    async def restore_from_trash(self, document_id: str, user_id: str) -> DocumentTrashResponse:
        """휴지통에서 문서 복구. 파일은 trash → drafts로 옮기고 DB는 단일 트랜잭션으로 갱신."""
        doc_id = int(document_id)
        check = await self.repo.check_document_writer(user_id=user_id, document_id=doc_id)
        if not check:
            raise DocumentAccessDenied()

        file_team_info = await self.repo.get_file_path_and_team_id(document_id=doc_id)
        if not file_team_info:
            raise DocumentPathError(detail="문서 경로 또는 팀 정보를 찾을 수 없습니다.")
        trash_path, team_id = file_team_info

        # 1. 파일 trash → drafts 복원
        new_path = restore_file_from_user_trash(
            source_path=trash_path, team_id=team_id, user_id=user_id
        )

        # 2. DB 단일 트랜잭션 (file_path + is_delete=False + AllTrashDocument 제거). 실패 시 파일 원상 복구
        try:
            await self.repo.restore_from_trash_atomic(
                user_id=user_id, document_id=doc_id, new_path=new_path
            )
        except Exception:
            try:
                from shutil import move as _move
                _move(new_path, trash_path)
            except Exception:
                pass
            raise

        return DocumentTrashResponse(document_id=document_id)

    async def start_editing(self, document_id: str, user_id: str) -> dict:
        """문서 편집 시작 — (source, user) 활성 작업본이 있으면 그걸 재사용, 없으면 새로 생성.

        - 원본을 호출하면 source = 원본id
        - 작업본을 호출하면 source = 원본id (작업본의 parent)
        - 재사용 조건: 같은 source + 같은 creator + status in (pending, editing, rejected) + is_delete=False + is_archived=False
        - 재사용 시: status를 'editing'으로 갱신하고 그대로 반환 (파일 추가 복사 없음)
        - 신규 시: 기존 동작 그대로 (파일 복사 + Document/Relation/Profile)
        """
        doc_id = int(document_id)
        await self.repo._ensure_is_archived_column()

        # source 정규화 — 작업본이면 그 부모를, 원본이면 자기 자신
        source_id = await self.repo.get_source_root_id(doc_id)

        # 이미 활성 작업본이 있나?
        existing_draft = await self.repo.find_active_draft(source_id=source_id, user_id=user_id)
        if existing_draft:
            # 편집 중 표시만 갱신해서 재사용
            await self.repo.set_document_workflow_status(int(existing_draft.id), "editing")
            return {
                "copy_document_id": int(existing_draft.id),
                "source_document_id": source_id,
                "file_path": existing_draft.file_path,
                "reused": True,
            }

        # 원본 파일 경로 + 팀 정보 (source 기준)
        file_team_info = await self.repo.get_file_path_and_team_id(document_id=source_id)
        if not file_team_info:
            raise DocumentPathError(detail="문서 경로 또는 팀 정보를 찾을 수 없습니다.")
        file_path, team_id = file_team_info

        # 원본 문서 정보 조회 (source 기준)
        original_doc = await self.repo.get_document_by_id(source_id)
        if not original_doc:
            raise DocumentPathError(detail="원본 문서를 찾을 수 없습니다.")

        # 파일 복사
        copy_path, copy_path_str = copy_file_to_user_drafts(
            source_path=file_path, team_id=team_id, user_id=user_id
        )

        # 복사본 Document 레코드 생성
        copy_doc = await self.repo.create_copy_document(
            title=original_doc.title,
            file_path=copy_path_str,
            extension=original_doc.extension,
            extracted_data=original_doc.extracted_data,
            source_document_id=source_id,
        )

        # 복사본에 대한 관계 레코드 생성 (원본 approver_id 상속)
        original_relation = await self.repo.get_document_relation(source_id)
        await self.repo.create_document_relation(
            document_id=copy_doc.id,
            team_id=team_id,
            creator_id=user_id,
            approver_id=original_relation.approver_id if original_relation else None,
        )

        # 원본 프로파일을 복사본에 그대로 복사 (편집 직후 평가가 가능하도록)
        original_profile_row = await self.repo.get_document_profile_row(source_id)
        if original_profile_row is not None:
            await self.repo.save_document_profile(
                document_id=copy_doc.id,
                profile_data=original_profile_row.profile_data,
                version=original_profile_row.version,
            )

        # 작업 중 표시 (라이프사이클 명확화)
        await self.repo.set_document_workflow_status(int(copy_doc.id), "editing")

        return {
            "copy_document_id": copy_doc.id,
            "source_document_id": source_id,
            "file_path": copy_path_str,
            "reused": False,
        }

    async def release_editing(self, document_id: str, user_id: str, new_status: str) -> None:
        """편집 해제: 복사본 상태를 pending(승인 대기) 또는 approved로 변경."""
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