from typing import Literal, List, Any, Dict
from pydantic import BaseModel, Field


class RouteDecision(BaseModel):
    """사용자 쿼리에 기반한 라우팅 결정."""
    classification: Literal["FIRST", "SECOND", "EXCEPTION"] = Field(
        default="EXCEPTION",
        description="사용자 쿼리가 해당하는 정확한 분류 유형."
    )


class LangGraphState(BaseModel):
    # None 대신 빈 문자열("") 또는 기본값 설정
    data: str = Field(default="")
    query: str = Field(default="")
    approve_user: str = Field(default="")
    redis_original_key: str = Field(default="")
    redis_tagged_key: str = Field(default="")
    iteration_count: int = Field(default=0)

    input_check : bool = Field(default = True)
    f_word_check : bool = Field(default = False)

    # Any/None 대신 기본 딕셔너리나 빈 리스트 사용
    extract_topic: Any = Field(default_factory=dict)
    classification: str = Field(default="first")
    selection_bool: bool = Field(default=False)
    selection: str = Field(default="")

    # List는 반드시 default_factory=list로 설정 (Redis 에러 방지 핵심)
    negative_sentence_id: List[str] = Field(default_factory=list)
    final_response: Any = Field(default_factory=dict)
    final_edit_response: Any = Field(default_factory = list)
    class Config:
        arbitrary_types_allowed = True


class MainTopicState(BaseModel):
    search_query: str = Field(default="")
    main_topic: List[str] = Field(default_factory=list)
    iter: int = Field(default=0, ge=0, le=5)
    needs_pass: bool = Field(default=True)
    has_input_docs: bool = Field(default=False)
    redis_document_id: str = Field(default="")
    final_response: Any = Field(default_factory=dict)
    selection_main_topic: List[dict] = Field(default_factory=list)
    selected_main_topic: str = Field(default="")

    class Config:
        arbitrary_types_allowed = True


class NegativeState(BaseModel):
    redis_original_key: str = Field(default="")
    main_topic_sentence: str = Field(default="")
    negative_sentence_id: List[str] = Field(default_factory=list)
    final_response: Any = Field(default_factory=dict)
    negative_selection_bool: bool = Field(default=True)

    class Config:
        arbitrary_types_allowed = True


class EditState(BaseModel):
    redis_original_key: str = Field(default="")
    negative_sentence_list: List[str] = Field(default_factory=list)
    final_response: Any = Field(default_factory=dict)
    final_edit_response: Any = Field(default_factory=list)

    class Config:
        arbitrary_types_allowed = True


class ExceptionState(BaseModel):
    exception_query: str = Field(default="")
    input_check : bool = Field(default = True)
    f_word_check : bool = Field(default = False)
    err_msg : str = Field(default = "")

    class Config:
        arbitrary_types_allowed = True