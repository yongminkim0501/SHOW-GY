import asyncio
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.depends import get_current_user, get_db, get_document_service, get_team_service, get_chatbot_service
from core.document_path import get_user_draft_upload_path
from models import ApproverPreference, Document, DocumentRelation, User
from schemas import RecentDocumentResponse, GetTrashResponse, DeleteResponse, GetAllDocumentResponse
from schemas.document_schema import DocumentStatusUpdateRequest, DocumentTrashResponse
from service.document.document_service import DocumentService
from service.document.extraction import run_extraction_pipeline
from service.document.preference_service import merge_accumulated_data
from service.team.team_service import TeamService
from service.chatbot.chatbot_service import ChatBotService

router = APIRouter()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".md", ".txt"}
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1MB
MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50MB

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

    # 1. DB 트랜잭션 먼저 (Document + Relation 한 번에 commit)
    new_doc = Document(
        title=safe_filename,
        file_path="",  # 파일 저장 후 업데이트
        extension=ext.lstrip("."),
        status="pending",
    )
    db.add(new_doc)
    await db.flush()  # id 생성만, commit 전

    relation = DocumentRelation(
        document_id=new_doc.id,
        team_id=team_id,
        creator_id=creator_id,
        approver_id=approver_id,
    )
    db.add(relation)
    await db.flush()

    # 2. 파일 저장 (스트리밍, 경로는 flush로 얻은 id 기반)
    save_path, path_for_db = get_user_draft_upload_path(
        team_id=team_id, user_id=creator_id, original_filename=safe_filename
    )
    try:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        total_size = 0
        with open(save_path, "wb") as f:
            while chunk := await file.read(UPLOAD_CHUNK_SIZE):
                total_size += len(chunk)
                if total_size > MAX_UPLOAD_SIZE:
                    f.close()
                    save_path.unlink(missing_ok=True)
                    await db.rollback()
                    raise HTTPException(
                        status_code=413,
                        detail=f"파일 크기가 {MAX_UPLOAD_SIZE // (1024*1024)}MB를 초과합니다."
                    )
                f.write(chunk)
    except HTTPException:
        raise
    except Exception as e:
        save_path.unlink(missing_ok=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"파일 저장 실패: {str(e)}")

    # 3. 파일 경로 업데이트 후 최종 commit
    new_doc.file_path = path_for_db
    try:
        await db.commit()
        await db.refresh(new_doc)
    except Exception as e:
        save_path.unlink(missing_ok=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"DB 커밋 실패: {str(e)}")

    # 4. 추출 파이프라인은 백그라운드로 실행 (응답 블로킹 방지)
    background_tasks.add_task(run_extraction_pipeline, db, new_doc.id)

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
    
    if not doc or doc.status != "completed": # status 체크 (completed or extracted 확인 필요)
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

        # 기존 누적값과 새 문서 스타일 병합 (여백 평균, 폰트 빈도, 페이지 크기 통계)
        merged = merge_accumulated_data(
            existing=pref.accumulated_data if pref else None,
            new_extracted=doc.extracted_data,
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

        await db.commit()

        return {"status": "success", "message": "승인 및 선호도 누적이 완료되었습니다."}
        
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