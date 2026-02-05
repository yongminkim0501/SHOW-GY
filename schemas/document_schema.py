'''
PDF의 정보가 JSON 형태로 저장되어 있다고 가정했을 때
페이지별 구조나 전체 텍스트, 요약, 폰트 정보 등을 포함하는 스키마 정의
'''
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, Dict, Any, List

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

    class Config:
        from_attributes = True

class DocumentTrashResponse:
    status:str = "success"
    document_id : str