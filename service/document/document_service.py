from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm.attributes import flag_modified

from core.exceptions import DocumentAccessDenied, DocumentPathError
from models import ApproverPreference, Document, DocumentProfile, DocumentRelation, RecentDocument
from schemas import DocumentTrashResponse, RecentDocumentResponse, GetTrashResponse, DeleteResponse, DocumentDataSchema, \
    GetAllDocumentResponse
from core.document_path import move_file_to_user_trash, restore_file_from_user_trash, create_user_directory, copy_file_to_user_drafts

from .converter.document_converter import markdown_to_html, html_to_delta, delta_to_html
from .preference_logic import format_style_profile, merge_accumulated_data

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

    # ─── List queries (라이브러리 / 휴지통 / 최근) ──────────────────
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

    # ─── 휴지통 ────────────────────────────────────────────────────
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

    # ─── 스타일 / 편집 ─────────────────────────────────────────────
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

    # ─── 포맷 변환 passthrough ─────────────────────────────────────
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

    # ─────────────────────────────────────────────────────────────────────
    # 라우터에서 추출한 비즈니스 로직 (2026-05-28 리팩토링)
    # 라우터는 이제 Depends + service 호출 + 응답 변환만 담당.
    # ─────────────────────────────────────────────────────────────────────

    async def require_access(self, user_id: str, document_id: int) -> None:
        """문서 접근 권한 검증 실패 시 404 발생 (존재 여부 노출 방지)."""
        has_access = await self.repo.check_document_access(user_id=user_id, document_id=document_id)
        if not has_access:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")

    async def touch_recent_document(self, db, user_id: str, document_id: int) -> None:
        """RecentDocument upsert — 실패는 무음 (사용자 응답에 영향 X)."""
        try:
            stmt = select(RecentDocument).where(
                RecentDocument.user_id == user_id,
                RecentDocument.document_id == document_id,
            )
            row = (await db.execute(stmt)).scalars().first()
            if row:
                row.accessed_at = datetime.now()
            else:
                db.add(RecentDocument(user_id=user_id, document_id=document_id))
            await db.commit()
        except Exception:
            await db.rollback()

    async def get_document_file(self, user_id: str, document_id: int) -> tuple[str, str, str]:
        """문서 원본 파일의 디스크 경로 반환 (권한 검증 + path traversal 차단).

        팀장(approver) 검토 시 원본 PDF 미리보기에 사용. 반환: (절대경로, 파일명, 확장자).
        """
        from pathlib import Path
        from core.document_path import BASE_DIR

        await self.require_access(user_id, document_id)
        doc = await self.repo.get_document_by_id(document_id)
        if not doc or not doc.file_path:
            raise HTTPException(status_code=404, detail="문서 파일을 찾을 수 없습니다.")

        p = Path(doc.file_path)
        if not p.is_absolute():
            p = Path.cwd() / p
        try:
            p.resolve().relative_to(BASE_DIR.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        if not p.exists():
            raise HTTPException(status_code=404, detail="문서 파일이 존재하지 않습니다.")

        ext = (doc.extension or p.suffix.lstrip(".") or "pdf").lower()
        filename = f"{doc.title or 'document'}.{ext}"
        return str(p), filename, ext

    # ─── Read APIs (단건/스타일/승인본/평가 준비) ─────────────────
    async def get_document_detail(self, db, user_id: str, document_id: int) -> dict:
        """단건 문서 조회 + RecentDocument 트래킹. 권한 검증 포함."""
        await self.require_access(user_id, document_id)
        doc = await self.repo.get_document_by_id(document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        await self.touch_recent_document(db, user_id, document_id)
        return {
            "id": doc.id,
            "title": doc.title,
            "file_path": doc.file_path,
            "extension": doc.extension,
            "status": doc.status,
            "extracted_data": doc.extracted_data,
            "register_date": str(doc.register_date) if doc.register_date else None,
            "source_document_id": doc.source_document_id,
        }

    async def get_leader_style(self, db, user_id: str, document_id: int) -> dict:
        """문서 승인자의 누적 스타일을 프론트(Quill/jsPDF)에 즉시 적용 가능한 형태로 반환."""
        await self.require_access(user_id, document_id)
        approver_id = await self.repo.get_approver_id_by_document(document_id)
        if not approver_id:
            return {"has_data": False, "data": None, "message": "승인자 정보가 없습니다."}

        stmt = select(ApproverPreference).where(ApproverPreference.approver_id == approver_id)
        pref = (await db.execute(stmt)).scalars().first()
        if not pref or not pref.accumulated_data or not isinstance(pref.accumulated_data, dict):
            return {
                "has_data": False, "data": None, "approver_id": approver_id,
                "message": "해당 팀장의 누적 스타일 데이터가 없습니다.",
            }

        accumulated = pref.accumulated_data
        margins = accumulated.get("avg_margins") or {}
        margins_resp: dict | None = None
        if any(margins.get(k) for k in ("top", "left", "bottom", "right")):
            margins_resp = {
                "top": round(float(margins.get("top", 0))),
                "bottom": round(float(margins.get("bottom", 0))),
                "left": round(float(margins.get("left", 0))),
                "right": round(float(margins.get("right", 0))),
            }

        page_sizes = accumulated.get("common_page_sizes") or []
        page_size: dict | None = None
        if page_sizes:
            first = page_sizes[0]
            page_size = {
                "width": round(float(first.get("width", 0)), 1),
                "height": round(float(first.get("height", 0)), 1),
            }

        top_fonts = accumulated.get("top_fonts") or []
        font_family = top_fonts[0]["name"] if top_fonts else None
        text_style = accumulated.get("text_style") or {}

        return {
            "has_data": True,
            "approver_id": approver_id,
            "data": {
                "margins": margins_resp,
                "fontFamily": font_family,
                "pageSize": page_size,
                "approvedDocumentCount": accumulated.get("approved_document_count", 0),
                "textStyleSummary": {
                    "dominantTone": text_style.get("dominant_tone"),
                    "politenessLevel": text_style.get("politeness_level"),
                    "preferredDateFormat": text_style.get("preferred_date_format"),
                    "preferredListFormat": text_style.get("preferred_list_format"),
                },
            },
        }

    async def get_approved_list_for_reference(self, user_id: str, document_id: int) -> dict:
        """같은 팀의 활성 승인본 목록 + default_ref_id."""
        await self.require_access(user_id, document_id)
        team_id = await self.repo.get_team_id_by_document(document_id)
        if not team_id:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        rows = await self.repo.get_approved_documents_by_team(team_id)
        data = [
            {
                "id": row["id"],
                "title": row["title"],
                "approver_id": row["approver_id"],
                "register_date": str(row["register_date"]) if row["register_date"] else None,
            }
            for row in rows
        ]
        return {"data": data, "default_ref_id": rows[0]["id"] if rows else None}

    async def prepare_evaluation_payload(self, user_id: str, document_id: int, ref_document_id: int | None) -> dict:
        """평가 요청용 inp/ref profile 묶음 준비. 외부 평가 서버 호출은 호출자 책임."""
        await self.require_access(user_id, document_id)
        inp_profile = await self.repo.get_document_profile(document_id)
        if not inp_profile:
            raise HTTPException(status_code=404, detail="평가 대상 문서의 프로파일이 없습니다. 문서 추출이 완료되었는지 확인하세요.")

        if ref_document_id:
            await self.require_access(user_id, ref_document_id)
        else:
            team_id = await self.repo.get_team_id_by_document(document_id)
            if not team_id:
                raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
            latest = await self.repo.get_latest_approved_document(team_id)
            if not latest:
                raise HTTPException(status_code=404, detail="팀에 승인된 레퍼런스 문서가 없습니다.")
            ref_document_id = latest["id"]

        ref_profile = await self.repo.get_document_profile(ref_document_id)
        if not ref_profile:
            raise HTTPException(status_code=404, detail="레퍼런스 문서의 프로파일이 없습니다.")
        return {
            "ref_document_id": ref_document_id,
            "inp_document_id": document_id,
            "ref_profile": ref_profile,
            "inp_profile": inp_profile,
        }

    # ─── Approval workflow (제출/반려/승인/검토 큐) ─────────────────
    async def approve_document(self, db, approver_user_id: str, document_id: int) -> dict:
        """팀장 승인 — status='completed'|'submitted' → 'approved', 스타일 누적, 같은 source의 이전 활성본 archive."""
        doc = (await db.execute(select(Document).where(Document.id == document_id))).scalars().first()
        if not doc or doc.status not in ("completed", "submitted"):
            raise HTTPException(status_code=400, detail="승인 가능한 상태가 아닙니다.")
        rel = (await db.execute(
            select(DocumentRelation).where(DocumentRelation.document_id == document_id)
        )).scalars().first()
        if not rel:
            raise HTTPException(status_code=404, detail="문서 관계 정보를 찾을 수 없습니다.")
        if rel.approver_id != approver_user_id:
            raise HTTPException(status_code=403, detail="해당 문서의 승인 권한이 없습니다.")

        try:
            pref = (await db.execute(
                select(ApproverPreference).where(ApproverPreference.approver_id == rel.approver_id)
            )).scalars().first()
            new_profile_data = (await db.execute(
                select(DocumentProfile.profile_data).where(DocumentProfile.document_id == document_id)
            )).scalars().first()
            merged = merge_accumulated_data(
                existing=pref.accumulated_data if pref else None,
                new_extracted=doc.extracted_data,
                new_profile_data=new_profile_data,
            )
            if not pref:
                db.add(ApproverPreference(
                    approver_id=rel.approver_id,
                    accumulated_data=merged,
                    total_approved_count=1,
                ))
            else:
                pref.accumulated_data = merged
                pref.total_approved_count = merged.get("approved_document_count", pref.total_approved_count + 1)
                pref.last_updated = datetime.utcnow()

            doc.status = "approved"
            doc.reject_reason = None  # 승인되면 이전 반려 사유 제거
            doc.is_archived = False

            archived_count = 0
            if doc.source_document_id:
                archive_result = await db.execute(
                    update(Document)
                    .where(
                        Document.source_document_id == doc.source_document_id,
                        Document.status == "approved",
                        Document.id != doc.id,
                        Document.is_archived == False,
                    )
                    .values(is_archived=True)
                )
                archived_count = int(archive_result.rowcount or 0)

            await db.commit()
            return {"archived_previous": archived_count}
        except HTTPException:
            raise
        except Exception as e:
            await db.rollback()
            raise HTTPException(status_code=500, detail=f"승인 처리 오류: {str(e)}")

    async def submit_for_review(self, db, user_id: str, document_id: int) -> dict:
        """작업본을 팀장 검토 대기로 제출. creator 본인만, status 전이: editing/pending/rejected → submitted."""
        row = (await db.execute(
            select(Document, DocumentRelation)
            .join(DocumentRelation, DocumentRelation.document_id == Document.id)
            .where(Document.id == document_id, Document.is_delete == False)
        )).first()
        if not row:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        doc, rel = row
        if rel.creator_id != user_id:
            raise HTTPException(status_code=403, detail="본인이 작성한 작업본만 제출할 수 있습니다.")
        if doc.source_document_id is None:
            raise HTTPException(status_code=400, detail="원본 문서는 제출 대상이 아닙니다.")
        if doc.status not in ("editing", "pending", "rejected"):
            raise HTTPException(status_code=400, detail=f"현재 상태({doc.status})에서는 제출할 수 없습니다.")
        if not rel.approver_id:
            raise HTTPException(status_code=400, detail="해당 팀의 팀장이 지정되지 않아 제출할 수 없습니다.")
        doc.status = "submitted"
        doc.reject_reason = None  # 재제출 시 이전 반려 사유 초기화 (묵은 사유가 남지 않도록)
        await db.commit()
        return {"approver_id": rel.approver_id}

    async def reject_submission(self, db, approver_user_id: str, document_id: int, reason: str | None) -> dict:
        """팀장이 제출된 작업본을 반려. 재제출 가능하도록 status='rejected'."""
        row = (await db.execute(
            select(Document, DocumentRelation)
            .join(DocumentRelation, DocumentRelation.document_id == Document.id)
            .where(Document.id == document_id, Document.is_delete == False)
        )).first()
        if not row:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        doc, rel = row
        if rel.approver_id != approver_user_id:
            raise HTTPException(status_code=403, detail="해당 문서의 승인 권한이 없습니다.")
        if doc.status != "submitted":
            raise HTTPException(status_code=400, detail=f"검토 대기 상태(submitted)가 아닙니다. 현재: {doc.status}")
        doc.status = "rejected"
        doc.reject_reason = (reason or "").strip() or None  # 작성자가 보관함에서 사유 확인
        await db.commit()
        return {"reason": reason}

    async def list_review_queue(self, db, approver_user_id: str, team_code: str) -> list[dict]:
        """팀장 검토 대기 큐 — 본인이 approver 인 status='submitted' 문서들."""
        rows = (await db.execute(
            select(
                Document.id, Document.title, Document.register_date, Document.source_document_id,
                DocumentRelation.creator_id,
            )
            .join(DocumentRelation, DocumentRelation.document_id == Document.id)
            .where(
                DocumentRelation.team_id == team_code,
                DocumentRelation.approver_id == approver_user_id,
                Document.status == "submitted",
                Document.is_delete == False,
            )
            .order_by(Document.register_date.asc())
        )).mappings().all()
        return [
            {
                "document_id": r["id"],
                "title": r["title"],
                "creator_id": r["creator_id"],
                "source_document_id": r["source_document_id"],
                "register_date": str(r["register_date"]) if r["register_date"] else None,
            }
            for r in rows
        ]

    async def review_queue_count(self, db, approver_user_id: str, team_code: str) -> int:
        """검토 대기 수 — 카드 배지 용."""
        from sqlalchemy import func as _func
        cnt = (await db.execute(
            select(_func.count(Document.id))
            .join(DocumentRelation, DocumentRelation.document_id == Document.id)
            .where(
                DocumentRelation.team_id == team_code,
                DocumentRelation.approver_id == approver_user_id,
                Document.status == "submitted",
                Document.is_delete == False,
            )
        )).scalar() or 0
        return int(cnt)

    # ─── Save / Mutation ───────────────────────────────────────────
    async def save_delta_content(self, db, user_id: str, document_id: int, delta_document: Any, title: str | None) -> None:
        """편집 중인 문서의 Delta 저장 + 선택적 title 변경. creator only."""
        if not await self.repo.check_document_writer(user_id=user_id, document_id=document_id):
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        doc = await self.repo.get_document_by_id(document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        if not delta_document:
            raise HTTPException(status_code=400, detail="delta_document가 필요합니다.")
        if title is not None:
            title_clean = str(title).strip()
            if not title_clean:
                raise HTTPException(status_code=400, detail="제목은 비워둘 수 없습니다.")
            if len(title_clean) > 200:
                raise HTTPException(status_code=400, detail="제목이 너무 깁니다 (최대 200자).")
            doc.title = title_clean
        current_data = doc.extracted_data or {}
        current_data["delta_document"] = delta_document
        doc.extracted_data = current_data
        flag_modified(doc, "extracted_data")
        await db.commit()