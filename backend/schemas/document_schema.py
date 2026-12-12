'''
PDF의 정보가 JSON 형태로 저장되어 있다고 가정했을 때
페이지별 구조나 전체 텍스트, 요약, 폰트 정보 등을 포함하는 스키마 정의
'''
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, Dict, Any, List, Literal

# 1. 페이지별 상세 구조 (여백, 폰트 등)
class PageLayoutSchema(BaseModel):
    page_number: int
    width: float
    height: float
    margins: Dict[str, float]  # {"top": 50.0, "left": 30.0, "bottom": 50.0, "right": 30.0}
    fonts: List[str]           # ["NanumGothic-Bold", "Arial", ...]

# 2. DB의 extracted_data 컬럼에 들어갈 전체 구조
class ExtractedDataSchema(BaseModel):
    text: Optional[str] = None
    summary: Optional[str] = None
    total_pages: Optional[int] = None
    common_fonts: Optional[List[str]] = None  # 문서 전체에서 사용된 주요 폰트들
    structure: Optional[List[PageLayoutSchema]] = None  # 페이지별 상세 레이아웃 정보

# 3. 문서 생성 시 (Request)
class DocumentCreate(BaseModel):
    title: str
    team_id: str
    approver_id: Optional[str] = None

# 4. 문서 응답 시 (Response)
class DocumentResponse(BaseModel):
    id: int
    title: str
    file_path: str
    extension: str
    status: str
    team_id: str
    creator_id: str
    approver_id: Optional[str]
    
    # 위에서 정의한 상세 데이터 규격 적용
    extracted_data: Optional[ExtractedDataSchema] = None 
    
    register_date: datetime

    model_config = {"from_attributes": True}

class DocumentTrashResponse(BaseModel):
    status: str = "success"
    document_id: str

class DocumentStatus:
    """문서 워크플로우 상태 상수"""
    PENDING = "pending"
    EDITING = "editing"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"

class DocumentStatusUpdateRequest(BaseModel):
    """편집 해제 시 허용 상태: pending 또는 approved"""
    status: Literal["pending", "approved"]

class DocumentDataSchema(BaseModel):
    id: int
    title: str
    file_path : str
    # status: 작성자(팀원)가 보관함에서 대기중/완료/반려 등을 확인하는 데 사용.
    status: str | None = None
    # reject_reason: 반려된 경우 팀장이 입력한 사유 (그 외엔 None).
    reject_reason: str | None = None
    team_id : str
    # team_name: 팀의 표시명(team_name 컬럼). 일부 레거시 쿼리에서 채우지 않을 수 있어 optional.
    team_name: str | None = None
    team_leader : str
    access_at : datetime

class RecentDocumentResponse(BaseModel):
    status : str
    data : list[DocumentDataSchema]

class DeleteResponse(BaseModel):
    status: str
    message : str

class GetTrashResponse(BaseModel):
    status : str
    data : list[DocumentDataSchema]

class GetAllDocumentResponse(BaseModel):
    status: str
    data : list[DocumentDataSchema]