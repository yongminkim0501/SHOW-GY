from typing import List, Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field

class LLMResponse(BaseModel):
    status : str
    data : Any # 나중에 구체적인 형태로 변환 필요 dict? # str?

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