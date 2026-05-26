import asyncio
import logging
import os
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.depends import get_current_user, get_db, get_document_service, get_team_service, get_chatbot_service
from core.document_path import get_user_draft_upload_path
from models import ApproverPreference, Document, DocumentRelation, RecentDocument, User
from schemas import RecentDocumentResponse, GetTrashResponse, DeleteResponse, GetAllDocumentResponse
from schemas.document_schema import DocumentStatusUpdateRequest, DocumentTrashResponse
from service.document.document_service import DocumentService
from service.document.extraction import run_extraction_pipeline
from service.document.preference_service import merge_accumulated_data
from service.document.summarize_pipeline import run_summarize_pipeline
from service.team.team_service import TeamService
from service.chatbot.chatbot_service import ChatBotService

logger = logging.getLogger(__name__)

router = APIRouter()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".md", ".txt"}
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1MB
MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50MB


async def _touch_recent_document(db: AsyncSession, user_id: str, document_id: int) -> None:
    """최근 문서 트래킹 — 사용자가 문서를 열거나 만들 때 RecentDocument 테이블에 upsert.
    있으면 accessed_at 갱신, 없으면 신규 insert. 실패해도 호출자 흐름은 깨지지 않게 try/except.
    (모델은 onupdate=func.now()로 자동 갱신되도록 되어있어 단순 ORM 변경만 해도 시간 자동 반영)
    """
    try:
        stmt = select(RecentDocument).where(
            RecentDocument.user_id == user_id,
            RecentDocument.document_id == document_id,
        )
        result = await db.execute(stmt)
        row = result.scalars().first()
        if row:
            row.accessed_at = datetime.now()
        else:
            db.add(RecentDocument(user_id=user_id, document_id=document_id))
        await db.commit()
    except Exception:
        await db.rollback()
        # 트래킹 실패는 사용자 응답에 영향 없게 무음 처리

@router.post("/all", response_model = GetAllDocumentResponse)
async def get_all_document(
        user: User = Depends(get_current_user),
        document_service : DocumentService = Depends(get_document_service)
):
    return await document_service.get_all_list(user_id = user.user_id)


@router.delete("/trash", response_model = DeleteResponse)
async def delete_trash_document(
        document_id : list[str],
        user: User = Depends(get_current_user),
        document_service : DocumentService = Depends(get_document_service),
        chatbot_service : ChatBotService = Depends(get_chatbot_service),
):
    # 문서 삭제 전 해당 문서의 대화 내역(Redis + DB) 정리 - 일부 실패해도 삭제는 진행
    await asyncio.gather(
        *(chatbot_service.delete_dialog_by_document(document_id=doc_id) for doc_id in document_id),
        return_exceptions=True,
    )
    return await document_service.delete_document_in_trash(user_id=user.user_id, document_id=document_id)

@router.get("/trash", response_model=GetTrashResponse)
async def get_trash_document_list(
        user: User = Depends(get_current_user),
        document_service: DocumentService = Depends(get_document_service)
):
    return await document_service.get_trash_list(user_id = user.user_id)

@router.post("/recent", response_model = RecentDocumentResponse)
async def get_recent_list(
    user: User = Depends(get_current_user),
    document_service : DocumentService = Depends(get_document_service)
):
    return await document_service.get_recent_list(user_id = user.user_id)

async def _require_document_access(
    document_service: DocumentService,
    user_id: str,
    document_id: int,
) -> None:
    """문서 접근 권한 검증 실패 시 404 발생 (존재 여부 노출 방지)."""
    has_access = await document_service.repo.check_document_access(
        user_id=user_id, document_id=document_id
    )
    if not has_access:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")


@router.get("/{document_id}")
async def get_document_detail(
        document_id: int,
        user: User = Depends(get_current_user),
        document_service: DocumentService = Depends(get_document_service),
        db: AsyncSession = Depends(get_db),
):
    """단건 문서 조회 — Library에서 문서 클릭 시 사용."""
    await _require_document_access(document_service, user.user_id, document_id)
    doc = await document_service.repo.get_document_by_id(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
    # 최근 문서 트래킹 (실패해도 응답 정상)
    await _touch_recent_document(db, user.user_id, document_id)
    return {
        "status": "success",
        "data": {
            "id": doc.id,
            "title": doc.title,
            "file_path": doc.file_path,
            "extension": doc.extension,
            "status": doc.status,
            "extracted_data": doc.extracted_data,
            "register_date": str(doc.register_date) if doc.register_date else None,
            "source_document_id": doc.source_document_id,
        }
    }


@router.get("/{document_id}/profile")
async def get_document_profile(
        document_id: int,
        user: User = Depends(get_current_user),
        document_service: DocumentService = Depends(get_document_service),
):
    """문서의 스타일 프로파일 조회 — 평가 시 ref/inp profile로 사용."""
    await _require_document_access(document_service, user.user_id, document_id)
    profile = await document_service.repo.get_document_profile(document_id)
    if not profile:
        raise HTTPException(status_code=404, detail="해당 문서의 프로파일이 없습니다.")
    return {"status": "success", "data": profile}


@router.get("/{document_id}/leader-style")
async def get_leader_style_for_document(
        document_id: int,
        user: User = Depends(get_current_user),
        document_service: DocumentService = Depends(get_document_service),
        db: AsyncSession = Depends(get_db),
):
    """문서 승인자(팀장)의 누적 스타일을 PDF/Quill에 즉시 적용 가능한 형태로 반환.

    프론트엔드는 이 응답을 받아:
    - margins → exportPdf에 그대로 전달
    - fontFamily → Quill 폰트 키, exportPdf 또는 quill.formatText에 사용
    - pageSize → jsPDF format 옵션
    - has_data=False면 누적 데이터가 없는 것 → 프론트는 사용자 기본값 유지
    """
    await _require_document_access(document_service, user.user_id, document_id)

    # 문서의 approver_id 조회
    approver_id = await document_service.repo.get_approver_id_by_document(document_id)
    if not approver_id:
        return {
            "status": "success",
            "has_data": False,
            "data": None,
            "message": "승인자 정보가 없습니다.",
        }

    # ApproverPreference 조회
    stmt = select(ApproverPreference).where(ApproverPreference.approver_id == approver_id)
    result = await db.execute(stmt)
    pref = result.scalars().first()

    if not pref or not pref.accumulated_data or not isinstance(pref.accumulated_data, dict):
        return {
            "status": "success",
            "has_data": False,
            "data": None,
            "approver_id": approver_id,
            "message": "해당 팀장의 누적 스타일 데이터가 없습니다.",
        }

    accumulated = pref.accumulated_data

    # 마진 (없으면 None)
    margins = accumulated.get("avg_margins") or {}
    if not any(margins.get(k) for k in ("top", "left", "bottom", "right")):
        margins = None
    else:
        margins = {
            "top": round(float(margins.get("top", 0))),
            "bottom": round(float(margins.get("bottom", 0))),
            "left": round(float(margins.get("left", 0))),
            "right": round(float(margins.get("right", 0))),
        }

    # 페이지 크기 (가장 자주 쓰인 것)
    page_sizes = accumulated.get("common_page_sizes") or []
    page_size = None
    if page_sizes:
        first = page_sizes[0]
        page_size = {
            "width": round(float(first.get("width", 0)), 1),
            "height": round(float(first.get("height", 0)), 1),
        }

    # 폰트 (가장 자주 쓰인 Quill 키)
    top_fonts = accumulated.get("top_fonts") or []
    font_family = top_fonts[0]["name"] if top_fonts else None

    # 텍스트 스타일은 메타로만 노출 (프론트는 안내 문구에만 사용)
    text_style = accumulated.get("text_style") or {}

    return {
        "status": "success",
        "has_data": True,
        "approver_id": approver_id,
        "data": {
            "margins": margins,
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


@router.get("/{document_id}/approved-list")
async def get_approved_documents_for_reference(
        document_id: int,
        user: User = Depends(get_current_user),
        document_service: DocumentService = Depends(get_document_service),
):
    """현재 문서와 같은 팀의 승인된 문서 목록 (레퍼런스 선택용).
    가장 최근 승인 문서가 첫 번째로 반환됩니다."""
    await _require_document_access(document_service, user.user_id, document_id)

    team_id = await document_service.repo.get_team_id_by_document(document_id)
    if not team_id:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")

    rows = await document_service.repo.get_approved_documents_by_team(team_id)
    return {
        "status": "success",
        "data": [
            {
                "id": row["id"],
                "title": row["title"],
                "approver_id": row["approver_id"],
                "register_date": str(row["register_date"]) if row["register_date"] else None,
            }
            for row in rows
        ],
        "default_ref_id": rows[0]["id"] if rows else None,
    }


@router.post("/{document_id}/evaluate")
async def evaluate_document(
        document_id: int,
        body: dict,
        user: User = Depends(get_current_user),
        document_service: DocumentService = Depends(get_document_service),
):
    """문서 평가 요청 — ref/inp profile을 조회하여 외부 평가 서버에 전달.
    body: { "ref_document_id": int (선택, 없으면 최근 승인 문서) }
    """
    # 입력 문서 권한 검증 + profile 조회
    await _require_document_access(document_service, user.user_id, document_id)
    inp_profile = await document_service.repo.get_document_profile(document_id)
    if not inp_profile:
        raise HTTPException(status_code=404, detail="평가 대상 문서의 프로파일이 없습니다. 문서 추출이 완료되었는지 확인하세요.")

    # 레퍼런스 문서 결정 (명시된 경우 권한 검증, 없으면 같은 팀의 최근 승인 문서 자동 선택)
    ref_document_id = body.get("ref_document_id")
    if ref_document_id:
        await _require_document_access(document_service, user.user_id, ref_document_id)
    else:
        team_id = await document_service.repo.get_team_id_by_document(document_id)
        if not team_id:
            raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
        latest = await document_service.repo.get_latest_approved_document(team_id)
        if not latest:
            raise HTTPException(status_code=404, detail="팀에 승인된 레퍼런스 문서가 없습니다.")
        ref_document_id = latest["id"]

    ref_profile = await document_service.repo.get_document_profile(ref_document_id)
    if not ref_profile:
        raise HTTPException(status_code=404, detail="레퍼런스 문서의 프로파일이 없습니다.")

    # 4. 외부 평가 서버 호출 (TODO: VPN 서버 URL 확정 후 연결)
    # evaluate_url = "https://{vpn-server}/api/v1/evaluate"
    # async with httpx.AsyncClient(timeout=60.0) as client:
    #     resp = await client.post(evaluate_url, json={
    #         "ref_profile": ref_profile,
    #         "inp_profile": inp_profile,
    #     })
    #     return resp.json()

    return {
        "status": "success",
        "message": "평가 서버 연동 대기 중 (placeholder)",
        "data": {
            "ref_document_id": ref_document_id,
            "inp_document_id": document_id,
            "ref_profile": ref_profile,
            "inp_profile": inp_profile,
        }
    }


@router.post("/summarize")
async def summarize_documents(
    query: str = Form(..., description="요약 관점/질의문"),
    team_name: str = Form(..., description="팀 이름 (개인용은 'personal')"),
    files: list[UploadFile] = File(..., description="요약할 파일들 (1개 이상)"),
    doc_types: list[str] = Form(
        default=[],
        description=(
            "files와 같은 순서로 각 파일의 유형 지정 "
            "(template/paper/meeting/official_report/general). "
            "비어있거나 짧으면 부족한 항목은 'general'로 처리"
        ),
    ),
    team_service: TeamService = Depends(get_team_service),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """여러 파일 + 사용자 질의 → 질의 관점에 맞춘 요약 Document 생성.

    응답: {status, data: {document_id, title}}
    프론트는 응답의 document_id 로 /summary/center/{id} 페이지로 이동하면 됨.
    """
    if not files:
        raise HTTPException(status_code=400, detail="파일을 1개 이상 업로드해야 합니다.")
    if not (query or "").strip():
        raise HTTPException(status_code=400, detail="요약 질의문이 비어 있습니다.")

    # 팀 정보 조회 (업로드와 동일한 패턴)
    team = await team_service.get_team_code_by_team_name(team_name=team_name)
    if not team:
        raise HTTPException(status_code=404, detail="팀을 찾을 수 없습니다.")
    team_id = team.team_id
    approver_id = await team_service.get_leader_id_by_team_code(team_code=team_id)

    try:
        result = await run_summarize_pipeline(
            db=db,
            files=files,
            query=query,
            team_id=team_id,
            user_id=user.user_id,
            approver_id=approver_id,
            doc_types=doc_types or None,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        # ANTHROPIC_API_KEY 미설정 등 환경 오류
        logger.error(f"[summarize] 환경 오류: {e}")
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.exception(f"[summarize] 파이프라인 실패: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="요약 생성에 실패했습니다.")

    # 최근 문서 트래킹 (실패 무시) — 업로드 직후 즉시 최근 목록에 잡히도록
    await _touch_recent_document(db, user.user_id, result["document_id"])

    return {
        "status": "success",
        "data": {
            "document_id": result["document_id"],
            "title": result["title"],
        },
    }


@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    team_name: str,
    file: UploadFile = File(...),
    team_service: TeamService = Depends(get_team_service),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    creator_id = user.user_id

    # 파일 이름/확장자 검증
    filename = file.filename or "file"
    safe_filename = Path(filename).name  # 경로 구분자 제거
    ext = Path(safe_filename).suffix.lower()
    if not ext or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"허용되지 않은 파일 형식입니다. 허용 확장자: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )

    # 팀 정보 조회
    team = await team_service.get_team_code_by_team_name(team_name=team_name)
    if not team:
        raise HTTPException(status_code=404, detail="팀을 찾을 수 없습니다.")
    team_id = team.team_id
    approver_id = await team_service.get_leader_id_by_team_code(team_code=team_id)

    # 원자성 보장 패턴: 파일을 먼저 (.partial → atomic rename) 디스크에 안전하게 쓰고,
    # 그 다음 DB 트랜잭션을 한 번에 commit. DB 실패 시 파일을 정리한다.
    # → flush 후 크래시로 빈 file_path row가 남는 문제 방지.

    # 1. 저장 경로 결정 (DB 작업 전)
    save_path, path_for_db = get_user_draft_upload_path(
        team_id=team_id, user_id=creator_id, original_filename=safe_filename
    )
    partial_path = save_path.with_suffix(save_path.suffix + ".partial")

    # 2. .partial 파일에 스트리밍 쓰기 + fsync
    try:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        total_size = 0
        with open(partial_path, "wb") as f:
            while chunk := await file.read(UPLOAD_CHUNK_SIZE):
                total_size += len(chunk)
                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=f"파일 크기가 {MAX_UPLOAD_SIZE // (1024*1024)}MB를 초과합니다.",
                    )
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())
    except HTTPException:
        partial_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        partial_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"파일 저장 실패: {str(e)}")

    # 3. .partial → 최종 경로로 atomic rename (POSIX 보장)
    try:
        os.replace(str(partial_path), str(save_path))
    except Exception as e:
        partial_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"파일 확정 실패: {str(e)}")

    # 4. DB 트랜잭션 (Document + Relation 한 번에 commit, file_path 사전 설정)
    new_doc = Document(
        title=safe_filename,
        file_path=path_for_db,
        extension=ext.lstrip("."),
        status="pending",
    )
    try:
        db.add(new_doc)
        await db.flush()

        relation = DocumentRelation(
            document_id=new_doc.id,
            team_id=team_id,
            creator_id=creator_id,
            approver_id=approver_id,
        )
        db.add(relation)
        await db.commit()
        await db.refresh(new_doc)
    except Exception as e:
        # DB 실패 시 이미 저장된 파일 정리 (orphan 방지)
        save_path.unlink(missing_ok=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"DB 커밋 실패: {str(e)}")

    # 4. 추출 파이프라인은 백그라운드로 실행 (응답 블로킹 방지)
    background_tasks.add_task(run_extraction_pipeline, db, new_doc.id)

    # 5. 최근 문서 트래킹 — 업로드 직후 즉시 최근 목록에 잡히도록
    await _touch_recent_document(db, creator_id, new_doc.id)

    return new_doc

@router.post("/approve/{document_id}")
async def approve_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc_id = document_id
    stmt = select(Document).where(Document.id == doc_id)
    result = await db.execute(stmt)
    doc = result.scalars().first()
    
    # 승인 가능 status: completed (기존 호환) 또는 submitted (검토 큐를 거쳐 올라온 작업본)
    if not doc or doc.status not in ("completed", "submitted"):
        raise HTTPException(status_code=400, detail="승인 가능한 상태가 아닙니다.")

    stmt_rel = select(DocumentRelation).where(DocumentRelation.document_id == doc_id)
    result_rel = await db.execute(stmt_rel)
    rel = result_rel.scalars().first()
    
    if not rel:
        raise HTTPException(status_code=404, detail="문서 관계 정보를 찾을 수 없습니다.")

    if rel.approver_id != user.user_id:
        raise HTTPException(status_code=403, detail="해당 문서의 승인 권한이 없습니다.")

    try:
        stmt_pref = select(ApproverPreference).where(ApproverPreference.approver_id == rel.approver_id)
        result_pref = await db.execute(stmt_pref)
        pref = result_pref.scalars().first()

        # 새 문서의 텍스트 스타일 프로파일도 함께 조회 (있으면)
        from models import DocumentProfile as _DocumentProfile
        stmt_profile = select(_DocumentProfile.profile_data).where(
            _DocumentProfile.document_id == doc_id
        )
        result_profile = await db.execute(stmt_profile)
        new_profile_data = result_profile.scalars().first()

        # 기존 누적값과 새 문서 스타일 병합:
        # - extracted_data: 여백/폰트/페이지 크기 (시각 스타일)
        # - profile_data: 톤/어휘/형식/구조 (텍스트 스타일)
        merged = merge_accumulated_data(
            existing=pref.accumulated_data if pref else None,
            new_extracted=doc.extracted_data,
            new_profile_data=new_profile_data,
        )

        if not pref:
            pref = ApproverPreference(
                approver_id=rel.approver_id,
                accumulated_data=merged,
                total_approved_count=1,
            )
            db.add(pref)
        else:
            pref.accumulated_data = merged
            pref.total_approved_count = merged.get("approved_document_count", pref.total_approved_count + 1)
            pref.last_updated = datetime.utcnow()

        doc.status = "approved"
        doc.is_archived = False  # 새 활성 승인본

        # 모델 B: 같은 source 의 이전 활성 승인본은 archived 처리
        archived_count = 0
        if doc.source_document_id:
            stmt_archive = (
                update(Document)
                .where(
                    Document.source_document_id == doc.source_document_id,
                    Document.status == "approved",
                    Document.id != doc.id,
                    Document.is_archived == False,
                )
                .values(is_archived=True)
            )
            archive_result = await db.execute(stmt_archive)
            archived_count = int(archive_result.rowcount or 0)

        await db.commit()

        return {
            "status": "success",
            "message": "승인 및 선호도 누적이 완료되었습니다.",
            "archived_previous": archived_count,
        }
        
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"승인 처리 오류: {str(e)}")

@router.get("/preference/{approver_id}")
async def get_approver_preference(
    approver_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.user_id != approver_id:
        raise HTTPException(status_code=403, detail="본인의 선호도 데이터만 조회할 수 있습니다.")

    stmt = select(ApproverPreference).where(ApproverPreference.approver_id == approver_id)
    result = await db.execute(stmt)
    preference = result.scalars().first()

    if not preference:
        raise HTTPException(status_code=404, detail="누적된 승인 데이터가 없습니다.")

    return preference.accumulated_data

@router.patch("/{document_id}/trash", response_model=DocumentTrashResponse, status_code=status.HTTP_200_OK)
async def move_to_trash_document(
    document_id: int,
    document_service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    return await document_service.move_to_trash(document_id=str(document_id), user_id=user.user_id)


@router.patch("/{document_id}/restore", response_model=DocumentTrashResponse, status_code=status.HTTP_200_OK)
async def restore_from_trash_document(
    document_id: int,
    document_service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    return await document_service.restore_from_trash(document_id=str(document_id), user_id=user.user_id)


@router.get("/{document_id}/approver-style")
async def get_document_approver_style(
    document_id: int,
    document_service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    """해당 문서 승인자의 누적 스타일 가이드를 조회 (편집 시작 시 활용)."""
    style = await document_service.get_style_profile_by_document(document_id=document_id)
    return {"status": "success", "data": {"style_profile": style or ""}}


@router.patch("/{document_id}/start-editing")
async def start_editing(
    document_id: int,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    result = await service.start_editing(document_id=str(document_id), user_id=user.user_id)
    return {
        "status": "success",
        "message": "복사본이 생성되었습니다.",
        "data": result,
    }


@router.patch("/{document_id}/content")
async def save_document_content(
    document_id: int,
    body: dict,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """편집 중인 문서의 Delta 콘텐츠를 저장합니다.
    creator 본인만 편집 가능 (팀 멤버도 임의로 편집 못 함)."""
    is_writer = await service.repo.check_document_writer(
        user_id=user.user_id, document_id=document_id
    )
    if not is_writer:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")

    doc = await service.repo.get_document_by_id(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")

    delta_document = body.get("delta_document")
    if not delta_document:
        raise HTTPException(status_code=400, detail="delta_document가 필요합니다.")

    # title 변경 옵션 — 클라이언트가 제목을 함께 저장할 때 사용
    title_raw = body.get("title")
    if title_raw is not None:
        title = str(title_raw).strip()
        if not title:
            raise HTTPException(status_code=400, detail="제목은 비워둘 수 없습니다.")
        if len(title) > 200:
            raise HTTPException(status_code=400, detail="제목이 너무 깁니다 (최대 200자).")
        doc.title = title

    current_data = doc.extracted_data or {}
    current_data["delta_document"] = delta_document
    doc.extracted_data = current_data

    from sqlalchemy.orm.attributes import flag_modified as _flag_modified
    _flag_modified(doc, "extracted_data")

    await db.commit()
    return {"status": "success", "message": "문서가 저장되었습니다."}


@router.patch("/{document_id}/status")
async def release_editing_status(
    document_id: int,
    body: DocumentStatusUpdateRequest,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    await service.release_editing(
        document_id=str(document_id), user_id=user.user_id, new_status=body.status
    )
    return {"status": "success"}


# ── 검토 워크플로우 (제출 / 반려 / 대기 큐) ──

@router.post("/{document_id}/submit")
async def submit_for_review(
    document_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """작업본을 팀장 검토 대기 상태로 제출. creator 본인만 가능.
    허용 출발 상태: editing | pending | rejected (반려본 재제출)
    """
    stmt = (
        select(Document, DocumentRelation)
        .join(DocumentRelation, DocumentRelation.document_id == Document.id)
        .where(Document.id == document_id, Document.is_delete == False)
    )
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
    doc, rel = row
    if rel.creator_id != user.user_id:
        raise HTTPException(status_code=403, detail="본인이 작성한 작업본만 제출할 수 있습니다.")
    if doc.source_document_id is None:
        raise HTTPException(status_code=400, detail="원본 문서는 제출 대상이 아닙니다.")
    if doc.status not in ("editing", "pending", "rejected"):
        raise HTTPException(status_code=400, detail=f"현재 상태({doc.status})에서는 제출할 수 없습니다.")
    if not rel.approver_id:
        raise HTTPException(status_code=400, detail="해당 팀의 팀장이 지정되지 않아 제출할 수 없습니다.")

    doc.status = "submitted"
    await db.commit()
    return {"status": "success", "message": "검토 대기 상태로 제출되었습니다.", "approver_id": rel.approver_id}


@router.post("/{document_id}/reject")
async def reject_submission(
    document_id: int,
    body: dict | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """팀장이 제출된 작업본을 반려. 사용자가 다시 편집해서 재제출할 수 있도록 status='rejected'.

    body (옵션): {"reason": "..."} — 현재는 로그/응답에만 사용, DB 보관은 후속 작업.
    """
    stmt = (
        select(Document, DocumentRelation)
        .join(DocumentRelation, DocumentRelation.document_id == Document.id)
        .where(Document.id == document_id, Document.is_delete == False)
    )
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
    doc, rel = row
    if rel.approver_id != user.user_id:
        raise HTTPException(status_code=403, detail="해당 문서의 승인 권한이 없습니다.")
    if doc.status != "submitted":
        raise HTTPException(status_code=400, detail=f"검토 대기 상태(submitted)가 아닙니다. 현재: {doc.status}")

    doc.status = "rejected"
    await db.commit()
    reason = (body or {}).get("reason") if isinstance(body, dict) else None
    return {
        "status": "success",
        "message": "반려되었습니다. 작성자가 다시 편집하여 재제출할 수 있습니다.",
        "reason": reason,
    }


@router.get("/team/{team_code}/review-queue")
async def list_review_queue(
    team_code: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """팀장 검토 대기 큐 — 본인이 approver 인 status='submitted' 문서들.
    response: 각 항목 {document_id, title, creator_id, register_date, source_document_id}
    """
    stmt = (
        select(
            Document.id,
            Document.title,
            Document.register_date,
            Document.source_document_id,
            DocumentRelation.creator_id,
        )
        .join(DocumentRelation, DocumentRelation.document_id == Document.id)
        .where(
            DocumentRelation.team_id == team_code,
            DocumentRelation.approver_id == user.user_id,
            Document.status == "submitted",
            Document.is_delete == False,
        )
        .order_by(Document.register_date.asc())
    )
    rows = (await db.execute(stmt)).mappings().all()
    return {
        "status": "success",
        "data": [
            {
                "document_id": r["id"],
                "title": r["title"],
                "creator_id": r["creator_id"],
                "source_document_id": r["source_document_id"],
                "register_date": str(r["register_date"]) if r["register_date"] else None,
            }
            for r in rows
        ],
    }


@router.get("/team/{team_code}/review-queue-count")
async def review_queue_count(
    team_code: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """팀장 카드 배지용 — submitted 문서 수 (본인이 approver)."""
    from sqlalchemy import func as _func
    stmt = (
        select(_func.count(Document.id))
        .join(DocumentRelation, DocumentRelation.document_id == Document.id)
        .where(
            DocumentRelation.team_id == team_code,
            DocumentRelation.approver_id == user.user_id,
            Document.status == "submitted",
            Document.is_delete == False,
        )
    )
    cnt = (await db.execute(stmt)).scalar() or 0
    return {"status": "success", "data": {"count": int(cnt)}}