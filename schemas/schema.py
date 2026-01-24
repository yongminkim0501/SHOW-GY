from typing import List, Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field

class LLMResponse(BaseModel):
    status : str
    data : dict # 나중에 구체적인 형태로 변환 필요 dict? # str?

class LLMFiveMainTopicResponse(BaseModel):
    status: str
    data: List[dict]

class Ban_type(Enum):
    WORD = "word"
    CONTEXT = "context"

class BanListResponse(BaseModel):
    type: Ban_type
    bans_list: List[str]

class CheckBanListResponse(BaseModel):
    ban_word: Optional[List[str]] = Field(default=None)
    ban_context: Optional[List[str]] = Field(default=None)

class ChatbotStepResponse(BaseModel):
    next_step: str = "SEARCHING"
    message: str = "선택하신 주제로 심층 분석을 시작합니다."
    data: Any = Field(default=None, description="부정문 리스트 및 관련 데이터")

class ChatbotRetryResponse(BaseModel):
    next_step: str = "재시도"
    message: str = "query문을 기반으로 새로운 분석 시작합니다."


class ChatRequest(BaseModel):
    thread_id: str # user_id
    action: str

    query: Optional[str] = None
    document: Optional[str] = None
    topic_id: Optional[str] = None

class FlatNode(BaseModel):
    id: str
    type: str
    content: Optional[str] = None
    parent_id: Optional[str] = None
    child_ids: List[str] = Field(default_factory=list)

class DocumentMetadata(BaseModel):
    root_order: List[str]
    doc_id: str