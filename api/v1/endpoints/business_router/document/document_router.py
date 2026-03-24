from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.depends import get_current_user, get_db, get_document_service, get_team_service
from core.document_path import get_user_draft_upload_path
from models import ApproverPreference, Document, DocumentRelation, User
from schemas import RecentDocumentResponse, GetTrashResponse, DeleteResponse, GetAllDocumentResponse
from schemas.document_schema import DocumentStatusUpdateRequest, DocumentTrashResponse
from service.document.document_service import DocumentService
from service.document.extraction import run_extraction_pipeline
from service.team.team_service import TeamService

router = APIRouter()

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
        document_service : DocumentService = Depends(get_document_service)
):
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
    team_name : str,
    file: UploadFile = File(...),
    team_service: TeamService = Depends(get_team_service),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    creator_id = user.user_id
    team = await team_service.get_team_code_by_team_name(team_name = team_name)
    if not team:
        raise HTTPException(status_code=404, detail="팀을 찾을 수 없습니다.")
    team_id = team.team_id
    save_path, path_for_db = get_user_draft_upload_path(team_id=team_id, user_id=creator_id, original_filename=file.filename or "file")
    approver_id = await team_service.get_leader_id_by_team_code(team_code = team_id)
    content = await file.read()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    save_path.write_bytes(content)

    new_doc = Document(
        title=file.filename or "file",
        file_path=path_for_db,
        extension=(file.filename or "").split(".")[-1] if file.filename else "",
        status="pending",
    )
    db.add(new_doc)
    await db.commit()
    await db.refresh(new_doc)

    relation = DocumentRelation(
        document_id=new_doc.id,
        team_id=team_id,
        creator_id=creator_id,
        approver_id=approver_id,
    )
    db.add(relation)
    await db.commit()

    await run_extraction_pipeline(db, new_doc.id)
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
        
        # doc.extracted_data는 JSON 필드이므로 바로 접근 가능
        new_data = doc.extracted_data.get("structure") if doc.extracted_data else None

        if not pref:
            pref = ApproverPreference(
                approver_id=rel.approver_id,
                accumulated_data=new_data,
                total_approved_count=1
            )
            db.add(pref)
        else:
            # 기존 데이터 병합 로직 (단순 예시)
            pref.accumulated_data = new_data 
            pref.total_approved_count += 1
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


@router.patch("/{document_id}/start-editing")
async def start_editing(
    document_id: int,
    service: DocumentService = Depends(get_document_service),
    user: User = Depends(get_current_user),
):
    await service.start_editing(document_id=str(document_id), user_id=user.user_id)
    return {"status": "success", "message": "문서가 편집 중 상태로 변경되었습니다."}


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