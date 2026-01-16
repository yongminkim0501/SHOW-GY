# show-gy-backend/api/v1/endpoints/business_router/document/document_router.py
import os
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from sqlalchemy.orm import Session
from api.v1.depends import get_db
from models import Document, DocumentRelation, ApproverPreference
from service.document.extraction import run_extraction_pipeline
from datetime import datetime

router = APIRouter()

@router.post("/upload")
async def upload_document(
    team_id: str, approver_id: str, creator_id: str, 
    file: UploadFile = File(...), db: Session = Depends(get_db)
):
    upload_dir = "media"
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, file.filename)
    
    with open(file_path, "wb") as buffer:
        buffer.write(await file.read())

    # 1. 문서 레코드 생성
    new_doc = Document(
        title=file.filename,
        file_path=file_path,
        extension=file.filename.split(".")[-1],
        status="pending"
    )
    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    # 2. 관계 정의 테이블 생성 
    relation = DocumentRelation(
        document_id=new_doc.id, team_id=team_id,
        creator_id=creator_id, approver_id=approver_id
    )
    db.add(relation)
    db.commit()

    # 3. 추출 파이프라인 호출
    run_extraction_pipeline(db, new_doc.id)
    return new_doc

# 승인시에 누적 데이터 업데이트하는 API

@router.post("/approve/{doc_id}")
async def approve_document(doc_id: int, db: Session = Depends(get_db)):
    
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc or doc.status != "extracted":
        raise HTTPException(status_code=400, detail="승인 가능한 상태가 아닙니다.")

    rel = db.query(DocumentRelation).filter(DocumentRelation.document_id == doc_id).first()
    
    try:
        # 선호도 누적 업데이트
        pref = db.query(ApproverPreference).filter(ApproverPreference.approver_id == rel.approver_id).first()
        new_data = doc.extracted_data.get("structure")

        if not pref:
            pref = ApproverPreference(
                approver_id=rel.approver_id,
                accumulated_data=new_data,
                total_approved_count=1
            )
            db.add(pref)
        else:
            # 기존 데이터와 새 데이터 병합 로직 (필요 시 로직 추가 가능)
            pref.accumulated_data = new_data 
            pref.total_approved_count += 1
            pref.last_updated = datetime.utcnow()

        doc.status = "approved"
        db.commit()
        return {"status": "success", "message": "승인 및 선호도 누적이 완료되었습니다."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"승인 처리 오류: {str(e)}")

@router.get("/preference/{approver_id}")
async def get_approver_preference(approver_id: str, db: Session = Depends(get_db)):
    # 누적된 선호도 데이터를 조회
    preference = db.query(ApproverPreference).filter(
        ApproverPreference.approver_id == approver_id
    ).first()
    
    if not preference:
        raise HTTPException(status_code=404, detail="누적된 승인 데이터가 없습니다.")
        
    return preference.accumulated_data