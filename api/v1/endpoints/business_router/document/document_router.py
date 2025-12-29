from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from sqlalchemy.orm import Session
import os

# 프로젝트 구조에 맞춘 임포트 경로
from database.local_develop_session import get_db
from models import Document

from schemas.document_schema import DocumentResponse 
from service.document.extraction import run_extraction_pipeline

router = APIRouter()

@router.post("/upload", response_model=DocumentResponse)
async def upload_document(
    team_id: str,
    approver_id: str,
    creator_id: str, 
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    # 1. 파일 저장 (root의 media 폴더 활용)
    upload_dir = "media"
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, file.filename)
    
    with open(file_path, "wb") as buffer:
        buffer.write(await file.read())

    # 2. DB 레코드 생성
    new_doc = Document(
        title=file.filename,
        file_path=file_path,
        extension=file.filename.split(".")[-1],
        team_id=team_id,
        creator_id=creator_id,
        approver_id=approver_id,
        status="pending"
    )
    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    # 3. 데이터 추출 서비스 호출
    run_extraction_pipeline(db, new_doc.id)

    return new_doc

@router.get("/preference/{approver_id}")
async def get_approver_preference(approver_id: str, db: Session = Depends(get_db)):
    # 승인자의 최근 승인 문서를 통해 스타일 가이드 제공
    last_doc = db.query(Document).filter(
        Document.approver_id == approver_id,
        Document.status == "completed"
    ).order_by(Document.id.desc()).first()
    
    if not last_doc:
        raise HTTPException(status_code=404, detail="승인자의 데이터가 없습니다.")
        
    return last_doc.extracted_data.get("structure")