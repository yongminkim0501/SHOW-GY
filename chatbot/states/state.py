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
    approve_user : str | None = None # 현재는 사용 x
    redis_original_key : str | None = None
    redis_tagged_key : str | None = None # 보류 -> 하위에 final_response가 저 기능을 대신하는 느낌
    iteration_count : int # 지금 당장은 사용할 이유가 없음, 어떠한 이유에서 반복 검색 혹은 무한 루프 빠질 수 있는 구조가 있다면 거기서 사용해야함
    extract_topic : str | Any | None = None # extract_topic을 일부 상태에서 final_response로 대체하는 느낌이 있어서 보류
    classification : str | None = "first" # dispatcher 에서 필요
    selection_bool : bool = False
    selection : str | None = "" # 이게 굳이 selection한 주제문을 가져올 필요 없이, 문장의 번호로 유지하는 게 맞지 않나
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

class ExceptionState(BaseModel):
    exception_query: str | None = None

    class Config:
        arbitrary_types_allowed = True