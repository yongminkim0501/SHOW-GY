from typing import TypedDict, List, Literal
from pydantic import BaseModel


class GraphState(TypedDict):
    doc_key: str

    iteration_count: int      # 몇 바퀴 돌았나 (무한루프 방지)
    has_critical_issue: bool  # 맥락/금지어 문제 여부
    has_minor_issue: bool     # 단순 문법 문제 여부

class IssueTag(BaseModel):
    sentence_id: int
    type: Literal["PASS", "GRAMMAR", "CONTEXT", "BAN_WORD", "SEARCH_REQ"]
    reason: str


class AnalysisResult(BaseModel):
    issues: List[IssueTag]