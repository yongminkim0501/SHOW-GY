from typing import TypedDict, Literal, List
from pydantic import BaseModel, Field
# 데이터 스키마 라인 비슷 (Graph State)
class RouteDecision(BaseModel):
    """사용자 쿼리에 기반한 라우팅 결정."""
    classification: Literal["FIRST", "SECOND", "EXCEPTION"] = Field(
        description="사용자 쿼리가 해당하는 정확한 분류 유형."
    )

class LangGraph_State(TypedDict):
    # 기존 필드
    query: str | None
    redis_original_key: str
    redis_tagged_key: str | None
    iteration_count: int
    extract_topic : str | None
    # [추가] Dispatcher가 판단한 경로를 저장할 필드
    # (first, second, exception 중 하나의 값을 가짐)
    classification: str