from typing import List, Optional
from enum import Enum

from pydantic import BaseModel, Field

class LLMResponse(BaseModel):
    status : str
    data : dict # 나중에 구체적인 형태로 변환 필요 dict? # str?

class Ban_type(Enum):
    WORD = "word"
    CONTEXT = "context"

class BanListResponse(BaseModel):
    type: Ban_type
    bans_list: List[str]

class CheckBanListResponse(BaseModel):
    ban_word: Optional[List[str]] = Field(default=None)
    ban_context: Optional[List[str]] = Field(default=None)

class CrawlingData(BaseModel):
    title: str
    paragraphs: List[str]
    content: str

class CrawlingDataList(BaseModel):
    DataList: List[CrawlingData]