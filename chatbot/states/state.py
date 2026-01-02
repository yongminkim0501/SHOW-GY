from typing import Literal, List, Any
from pydantic import BaseModel, Field

class RouteDecision(BaseModel):
    """사용자 쿼리에 기반한 라우팅 결정."""
    classification: Literal["FIRST", "SECOND", "EXCEPTION"] = Field(
        description="사용자 쿼리가 해당하는 정확한 분류 유형."
    )

class LangGraphState(BaseModel):
    data: str | None
    query : str | None
    approve_user : str | None = None
    redis_original_key : str | None = None
    redis_tagged_key : str | None = None
    iteration_count : int # Iteration과 같은 반복 되어야 할 파트가 사용자 피드백에 의해서 정의될 예정이라 state에 iteration이 필요할 지 모르겠음
    extract_topic : str | Any | None = None
    classification : str | None = "first"
    selection_bool : bool = False
    selection : str | None = ""
    negative_sentence_id : List[str] | None = None
    final_response : Any | None = None
    # [추가] Dispatcher가 판단한 경로를 저장할 필드
    # (first, second, exception 중 하나의 값을 가짐)

class MainTopicState(BaseModel):
    search_query: str | None = None
    main_topic: List[str] = Field(default_factory=list)
    iter: int = Field(default=0, ge=0, le=5, description="반복 횟수 (최대 5회)")
    needs_pass: bool = True
    has_input_docs: bool = False
    redis_document_id: str | None = None
    final_response: Any | None = None
    selection_main_topic : List[dict] | None = None

    class Config:
        arbitrary_types_allowed = True

class NegativeState(BaseModel):
    redis_original_key: str | None = None
    main_topic_sentence: str | None = None
    negative_sentence_id: List[str] | None = None
    final_response: Any | None = None
    negative_selection_bool: bool = True

    class Config:
        arbitrary_types_allowed = True

class EditState(BaseModel):
    redis_original_key: str | None = None
    negative_dict_list : List[dict] | None = None
    final_response : Any | None = None
    final_edit_response: List[dict] | None = None
    class Config:
        arbitrary_types_allowed = True