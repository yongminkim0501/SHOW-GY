import os
from datetime import datetime
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from api.v1.depends import get_db, get_document_service, get_current_user
from models import Document, DocumentRelation, ApproverPreference, User
from service.document.document_service import DocumentService
from service.document.extraction import run_extraction_pipeline
from schemas.document_schema import DocumentTrashResponse

router = APIRouter()

@router.post("/upload")
async def upload_document(
    team_id: str,
    approver_id: str,
    creator_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    upload_dir = "media"
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, file.filename)
    
    # 비동기 파일 읽기/쓰기
    content = await file.read()
    with open(file_path, "wb") as buffer:
        buffer.write(content)

    # 1. 문서 레코드 생성
    new_doc = Document(
        title=file.filename,
        file_path=file_path,
        extension=file.filename.split(".")[-1],
        status="pending"
    )
    db.add(new_doc)
    
    # [await] 커밋 및 리프레시
    await db.commit()
    await db.refresh(new_doc)

    # 2. 관계 정의 테이블 생성
    relation = DocumentRelation(
        document_id=new_doc.id,
        team_id=team_id,
        creator_id=creator_id,
        approver_id=approver_id
    )
    db.add(relation)
    await db.commit()

    # 3. 추출 파이프라인 호출 
    await run_extraction_pipeline(db, new_doc.id)
    
    return new_doc

@router.post("/approve/{doc_id}")
async def approve_document(doc_id: int, db: AsyncSession = Depends(get_db)):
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
async def get_approver_preference(approver_id: str, db: AsyncSession = Depends(get_db)):
    # [await] & [select]
    stmt = select(ApproverPreference).where(ApproverPreference.approver_id == approver_id)
    result = await db.execute(stmt)
    preference = result.scalars().first()
    
    if not preference:
        raise HTTPException(status_code=404, detail="누적된 승인 데이터가 없습니다.")
        
    return preference.accumulated_data

@router.patch("/document/{document_id}/trash", response_model=DocumentTrashResponse, status_code = status.HTTP_200_OK)
async def move_to_trash_document(
        document_id: str,
        service: DocumentService = Depends(get_document_service),
        user: User = Depends(get_current_user)
):
    return await service.move_to_trash(document_id = document_id, user_id = user.user_id)