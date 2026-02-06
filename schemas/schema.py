from typing import List, Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field

class LLMResponse(BaseModel):
    status : str
    response_type : Optional[str] = None  # 응답 타입: "selection_main_topic", "negative_selection", "final_edit", "exception"
    data : Any # 나중에 구체적인 형태로 변환 필요 dict? # str?
    message : Optional[str] = None  # 예외 메시지 등
    title: str # 최초 시행 시에만, 업데이트 되고 나머지는 "" -> 빈 문자열 일때는 업데이트 x

class Ban_type(Enum):
    WORD = "word"
    CONTEXT = "context"

class BanListResponse(BaseModel):
    type: Ban_type
    bans_list: List[str]

class CheckBanListResponse(BaseModel):
    ban_word: Optional[List[str]] = Field(default=None)
    ban_context: Optional[List[str]] = Field(default=None)

class ChatRequest(BaseModel):
    thread_id: str # user_id
    action: str

    query: Optional[str] = None
    document: Optional[str] = None  # 원본 HTML 문서
    json_document: Optional[List[Dict[str, Any]]] = None  # 파싱된 트리 구조 (Quill HTML 파싱 결과)
    topic_id: Optional[str] = None
    negative_id: Optional[str] = None

class FlatNode(BaseModel):
    id: str
    type: str
    content: Optional[str] = None
    parent_id: Optional[str] = None
    child_ids: List[str] = Field(default_factory=list)

class DocumentMetadata(BaseModel):
    root_order: List[str]
    doc_id: str