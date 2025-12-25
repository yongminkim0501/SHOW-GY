from typing import Literal, List
from pydantic import BaseModel, Field

class RouteDecision(BaseModel):
    """사용자 쿼리에 기반한 라우팅 결정."""
    classification: Literal["FIRST", "SECOND", "EXCEPTION"] = Field(
        description="사용자 쿼리가 해당하는 정확한 분류 유형."
    )

class LangGraph_State(BaseModel):
    data: str | None
    query : str | None
    approve_user : str | None
    redis_original_key : str | None
    redis_tagged_key : str | None
    iteration_count : int
    extract_topic : str | None
    # [추가] Dispatcher가 판단한 경로를 저장할 필드
    # (first, second, exception 중 하나의 값을 가짐)

class MainTopicState(BaseModel):
    search_query: str = Field(default="", description="검색 쿼리")
    main_topic: List[str] = Field(default_factory=list, description="주제 후보들")
    iter: int = Field(default=0, ge=0, le=5, description="반복 횟수 (최대 5회)")
    needs_both: bool = False
    has_internal_docs: bool = False
    has_input_docs: bool = True

    class Config:
        arbitrary_types_allowed = True