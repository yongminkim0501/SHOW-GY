from typing import List
from enum import Enum

from pydantic import BaseModel, Field

class LLM_Response(BaseModel):
    status : str
    data : dict # 나중에 구체적인 형태로 변환 필요 dict? # str?

class Ban_type(Enum):
    WORD = "word"
    CONTEXT = "context"

class Ban_List_Response(BaseModel):
    type: Ban_type
    bans_list: List[str]

class Check_Ban_List_Response(BaseModel):
    ban_word : List[str] | None
    ban_context: List[str] | None

class TopicExtraction(BaseModel):
    topic: str = Field(description="문서에서 추출한 주제문") | None
    approve_user: str | None = Field(description="승인자 이름") | None

class CheckBanWord(BaseModel):
    negative_sentence_List = List[str] | None

class CrawlingData(BaseModel):
    title: str
    paragraphs: List[str]
    content: str

class CrawlingDataList(BaseModel):
    DataList: List[CrawlingData]