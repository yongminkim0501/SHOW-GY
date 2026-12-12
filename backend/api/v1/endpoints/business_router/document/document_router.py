"""문서 라우터 — 얇은 라우팅 + 응답 변환만. 비즈니스 로직은 모두 DocumentService 에 위임.

라우터의 책임:
  1. Depends 로 의존성 주입
  2. service 메서드 호출 + 응답 포맷팅 ({"status":"success", "data":...})
  3. 파일 업로드처럼 multipart 파싱이 라우터 책임인 경우만 인라인 처리

리팩토링 이전:
  - 라우터에 SQL 직접 작성, 모델 직접 import, _touch_recent_document 같은 helper 정의
  - 826줄 → 약 250줄로 축소

DEPRECATED 엔드포인트는 주석으로 보존 (필요 시 복구).
"""
import asyncio
import logging
import os
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.depends import get_current_user, get_db, get_document_service, get_team_service, get_chatbot_service
from core.document_path import get_user_draft_upload_path
from models import Document, DocumentRelation, User
from schemas import RecentDocumentResponse, GetTrashResponse, DeleteResponse, GetAllDocumentResponse
from schemas.document_schema import DocumentStatusUpdateRequest, DocumentTrashResponse
from service.document.document_service import DocumentService
from service.document.pipeline.extraction import run_extraction_pipeline
from service.document.pipeline.summarize_pipeline import run_summarize_pipeline
from service.team.team_service import TeamService
from service.chatbot.chatbot_service import ChatBotService

logger = logging.getLogger(__name__)

router = APIRouter()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".md", ".txt"}
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1MB
MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50MB


# ─── 라이브러리 / 휴지통 ─────────────────────────────────────

@router.post("/all", response_model=GetAllDocumentResponse)
async def get_all_document(
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
):
    return await service.get_all_list(user_id=user.user_id)


@router.delete("/trash", response_model=DeleteResponse)
async def delete_trash_document(
    document_id: list[str],
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
):
    # 문서 삭제 전 해당 문서의 대화 내역(Redis + DB) 정리 — 일부 실패해도 삭제는 진행
    await asyncio.gather(
        *(chatbot_service.delete_dialog_by_document(document_id=doc_id) for doc_id in document_id),
        return_exceptions=True,
    )
    return await service.delete_document_in_trash(user_id=user.user_id, document_id=document_id)


@router.get("/trash", response_model=GetTrashResponse)
async def get_trash_document_list(
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
):
    return await service.get_trash_list(user_id=user.user_id)


@router.post("/recent", response_model=RecentDocumentResponse)
async def get_recent_list(
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
):
    return await service.get_recent_list(user_id=user.user_id)


# ─── 단건 조회 / 메타 ─────────────────────────────────────────

@router.get("/{document_id}")
async def get_document_detail(
    document_id: int,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    db: AsyncSession = Depends(get_db),
):
    """Library 에서 문서 클릭 시 사용 — 접근 권한 검증 + RecentDocument 트래킹."""
    data = await service.get_document_detail(db=db, user_id=user.user_id, document_id=document_id)
    return {"status": "success", "data": data}


@router.get("/{document_id}/file")
async def get_document_file(
    document_id: int,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
):
    """문서 원본 파일(PDF 등)을 인라인으로 서빙 — 팀장 검토 시 PDF 미리보기용. 권한 검증 포함."""
    path, filename, ext = await service.get_document_file(user_id=user.user_id, document_id=document_id)
    media = "application/pdf" if ext == "pdf" else None
    return FileResponse(path, media_type=media, headers={"Content-Disposition": "inline"})


@router.get("/{document_id}/leader-style")
async def get_leader_style_for_document(
    document_id: int,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    db: AsyncSession = Depends(get_db),
):
    """팀장 누적 스타일을 프론트(Quill/jsPDF)에 적용 가능한 형태로 반환."""
    payload = await service.get_leader_style(db=db, user_id=user.user_id, document_id=document_id)
    return {"status": "success", **payload}


@router.get("/{document_id}/approved-list")
async def get_approved_documents_for_reference(
    document_id: int,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
):
    """같은 팀의 활성 승인본 목록 (레퍼런스 선택용). 최신순."""
    payload = await service.get_approved_list_for_reference(user_id=user.user_id, document_id=document_id)
    return {"status": "success", **payload}


@router.post("/{document_id}/evaluate")
async def evaluate_document(
    document_id: int,
    body: dict,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
):
    """평가 요청 — ref/inp profile 묶음 준비. 외부 평가 서버 호출은 TODO (placeholder)."""
    payload = await service.prepare_evaluation_payload(
        user_id=user.user_id,
        document_id=document_id,
        ref_document_id=body.get("ref_document_id"),
    )
    # TODO: VPN 평가 서버 확정 후 httpx.AsyncClient로 호출
    return {"status": "success", "message": "평가 서버 연동 대기 중 (placeholder)", "data": payload}


# ─── 업로드 / 요약 (multipart 파싱이 라우터 책임이라 일부 인라인) ─────────

@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    team_name: str,
    file: UploadFile = File(...),
    team_service: TeamService = Depends(get_team_service),
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """단일 파일 업로드 — atomic write 후 백그라운드 추출 파이프라인 트리거.

    원자성 패턴: .partial → fsync → os.replace → DB commit. DB 실패 시 파일 정리.
    """
    creator_id = user.user_id
    filename = file.filename or "file"
    safe_filename = Path(filename).name
    ext = Path(safe_filename).suffix.lower()
    if not ext or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"허용되지 않은 파일 형식입니다. 허용 확장자: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    team = await team_service.get_team_code_by_team_name(team_name=team_name)
    if not team:
        raise HTTPException(status_code=404, detail="팀을 찾을 수 없습니다.")
    team_id = team.team_id
    approver_id = await team_service.get_leader_id_by_team_code(team_code=team_id)

    save_path, path_for_db = get_user_draft_upload_path(
        team_id=team_id, user_id=creator_id, original_filename=safe_filename
    )
    partial_path = save_path.with_suffix(save_path.suffix + ".partial")

    # 1. .partial 스트리밍 쓰기 + fsync
    try:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        total_size = 0
        with open(partial_path, "wb") as f:
            while chunk := await file.read(UPLOAD_CHUNK_SIZE):
                total_size += len(chunk)
                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=f"파일 크기가 {MAX_UPLOAD_SIZE // (1024 * 1024)}MB를 초과합니다.",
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

    # 2. atomic rename
    try:
        os.replace(str(partial_path), str(save_path))
    except Exception as e:
        partial_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"파일 확정 실패: {str(e)}")

    # 3. DB 단일 트랜잭션
    new_doc = Document(title=safe_filename, file_path=path_for_db, extension=ext.lstrip("."), status="pending")
    try:
        db.add(new_doc)
        await db.flush()
        db.add(DocumentRelation(
            document_id=new_doc.id, team_id=team_id, creator_id=creator_id, approver_id=approver_id,
        ))
        await db.commit()
        await db.refresh(new_doc)
    except Exception as e:
        save_path.unlink(missing_ok=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"DB 커밋 실패: {str(e)}")

    background_tasks.add_task(run_extraction_pipeline, db, new_doc.id)
    await service.touch_recent_document(db, creator_id, new_doc.id)
    return new_doc


@router.post("/summarize")
async def summarize_documents(
    query: str = Form(..., description="요약 관점/질의문"),
    team_name: str = Form(..., description="팀 이름 (개인용은 'personal')"),
    files: list[UploadFile] = File(..., description="요약할 파일들 (1개 이상)"),
    doc_types: list[str] = Form(default=[], description="files와 같은 순서로 각 파일의 doc_type (template/paper/meeting/official_report/general)"),
    team_service: TeamService = Depends(get_team_service),
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """멀티 파일 + 채팅창 query → 요약 Document 생성. 프론트는 응답의 document_id 로 페이지 이동."""
    if not files:
        raise HTTPException(status_code=400, detail="파일을 1개 이상 업로드해야 합니다.")
    if not (query or "").strip():
        raise HTTPException(status_code=400, detail="요약 질의문이 비어 있습니다.")

    team = await team_service.get_team_code_by_team_name(team_name=team_name)
    if not team:
        raise HTTPException(status_code=404, detail="팀을 찾을 수 없습니다.")
    team_id = team.team_id
    approver_id = await team_service.get_leader_id_by_team_code(team_code=team_id)

    try:
        result = await run_summarize_pipeline(
            db=db, files=files, query=query, team_id=team_id, user_id=user.user_id,
            approver_id=approver_id, doc_types=doc_types or None,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        logger.error(f"[summarize] 환경 오류: {e}")
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.exception(f"[summarize] 파이프라인 실패: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="요약 생성에 실패했습니다.")

    await service.touch_recent_document(db, user.user_id, result["document_id"])
    return {"status": "success", "data": {"document_id": result["document_id"], "title": result["title"]}}


# ─── 휴지통 / 편집 ────────────────────────────────────────────

@router.patch("/{document_id}/trash", response_model=DocumentTrashResponse, status_code=status.HTTP_200_OK)
async def move_to_trash_document(
    document_id: int,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    return await service.move_to_trash(document_id=str(document_id), user_id=user.user_id)


@router.patch("/{document_id}/restore", response_model=DocumentTrashResponse, status_code=status.HTTP_200_OK)
async def restore_from_trash_document(
    document_id: int,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    return await service.restore_from_trash(document_id=str(document_id), user_id=user.user_id)


@router.patch("/{document_id}/start-editing")
async def start_editing(
    document_id: int,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    result = await service.start_editing(document_id=str(document_id), user_id=user.user_id)
    return {"status": "success", "message": "복사본이 생성되었습니다.", "data": result}


@router.patch("/{document_id}/content")
async def save_document_content(
    document_id: int,
    body: dict,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """편집 중인 문서 Delta 저장. creator only."""
    await service.save_delta_content(
        db=db, user_id=user.user_id, document_id=document_id,
        delta_document=body.get("delta_document"), title=body.get("title"),
    )
    return {"status": "success", "message": "문서가 저장되었습니다."}


@router.patch("/{document_id}/status")
async def release_editing_status(
    document_id: int,
    body: DocumentStatusUpdateRequest,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    await service.release_editing(document_id=str(document_id), user_id=user.user_id, new_status=body.status)
    return {"status": "success"}


# ─── 승인 워크플로우 (제출 / 반려 / 승인 / 검토 큐) ─────────────

@router.post("/approve/{document_id}")
async def approve_document(
    document_id: int,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    db: AsyncSession = Depends(get_db),
):
    """팀장이 승인. status: completed|submitted → approved. 스타일 누적 + 이전 활성본 archive."""
    result = await service.approve_document(db=db, approver_user_id=user.user_id, document_id=document_id)
    return {
        "status": "success",
        "message": "승인 및 선호도 누적이 완료되었습니다.",
        "archived_previous": result["archived_previous"],
    }


@router.post("/{document_id}/submit")
async def submit_for_review(
    document_id: int,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    db: AsyncSession = Depends(get_db),
):
    """작업본을 팀장 검토 대기 상태로 제출. creator 본인만."""
    result = await service.submit_for_review(db=db, user_id=user.user_id, document_id=document_id)
    return {
        "status": "success",
        "message": "검토 대기 상태로 제출되었습니다.",
        "approver_id": result["approver_id"],
    }


@router.post("/{document_id}/reject")
async def reject_submission(
    document_id: int,
    body: dict | None = None,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    db: AsyncSession = Depends(get_db),
):
    """팀장이 제출된 작업본을 반려 (재제출 가능)."""
    reason = (body or {}).get("reason") if isinstance(body, dict) else None
    result = await service.reject_submission(db=db, approver_user_id=user.user_id, document_id=document_id, reason=reason)
    return {
        "status": "success",
        "message": "반려되었습니다. 작성자가 다시 편집하여 재제출할 수 있습니다.",
        "reason": result["reason"],
    }


@router.get("/team/{team_code}/review-queue")
async def list_review_queue(
    team_code: str,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    db: AsyncSession = Depends(get_db),
):
    """팀장 검토 대기 큐."""
    data = await service.list_review_queue(db=db, approver_user_id=user.user_id, team_code=team_code)
    return {"status": "success", "data": data}


@router.get("/team/{team_code}/review-queue-count")
async def review_queue_count(
    team_code: str,
    user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
    db: AsyncSession = Depends(get_db),
):
    """카드 배지 카운트."""
    count = await service.review_queue_count(db=db, approver_user_id=user.user_id, team_code=team_code)
    return {"status": "success", "data": {"count": count}}


# ─── [DEPRECATED 2026-05-28] 미사용 엔드포인트 ─────────────────
# 프론트 호출 없음. 외부 호환 필요 없으면 다음 릴리스에 삭제.
#
# @router.get("/{document_id}/profile")  → /leader-style 또는 /evaluate 가 같은 데이터 노출
# @router.get("/{document_id}/approver-style")  → /leader-style 이 더 풍부
# @router.get("/preference/{approver_id}")  → /leader-style 이 적용 가능 형태로 반환
