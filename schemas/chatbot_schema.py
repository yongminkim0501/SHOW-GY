from typing import Any, Optional, List, Dict

from pydantic import BaseModel, Field

class ChatbotMainTopicData(BaseModel):
    """response_type == "selection_main_topic" 일 때 data."""
    final_response: List[Dict[str, Any]] = Field(default_factory=list)

class ChatbotNegativeSelectionData(BaseModel):
    """부정문 선택 관련 데이터 모델"""
    final_response: Dict[str, Any] = Field(default_factory=dict)
    negative_id_list: List[Any] = Field(default_factory=list)
    negative_id: List[Any] = Field(default_factory=list)
    negative_sentence_list: List[Any] = Field(default_factory=list)
    negative_sentence_reason: List[Any] = Field(default_factory=list)
    highlighted_html: str = ""

class ChatbotFinalEditData(BaseModel):
    """최종 편집 데이터 모델"""
    final_response: str = ""

class ChatbotExceptionData(BaseModel):
    """예외 상황 데이터 모델"""
    final_response: Any = None
    exception_final_response: Any = None

class ChatbotResponse(BaseModel):
    """API 최종 응답 규격"""
    status: str = "success"
    response_type: str
    data: Dict[str, Any]
    message: Optional[str] = None
    title: str = ""

from typing import Literal, Any

from pydantic import BaseModel


# ----- action 타입 -----
ChatbotAction = Literal[
    "first",
    "selection_main_topic",
    "selection_negative_topic",
    "edit_document",
    "exception",
]

# ----- 공통: 모든 요청에 필요 -----
# (아래 Request들에 thread_id, action 포함)

# ----- action별 body (data 부분만) -----
class FirstChatbotData(BaseModel):
    query: str
    document: str
    json_document: list[dict[str, Any]]  # API는 list of dict. str이면 파싱된 JSON 문자열일 수 있음


class SelectMainTopicData(BaseModel):
    topic_id: str


class NegativeData(BaseModel):
    negative_id: str  # API가 한 번에 하나만 받음. 여러 개면 요청을 여러 번 보내거나, 백엔드가 list 받도록 확장 필요


# ----- Request 모델 (data를 인스턴스 필드로) -----
class FirstChatbotRequest(BaseModel):
    thread_id: str
    action: Literal["first"] = "first"
    data: FirstChatbotData


class SelectMainTopicRequest(BaseModel):
    thread_id: str
    action: Literal["selection_main_topic"] = "selection_main_topic"
    data: SelectMainTopicData


class SelectionNegativeRequest(BaseModel):
    thread_id: str
    action: Literal["selection_negative_topic"] = "selection_negative_topic"
    data: NegativeData


def to_chatbot_payload(req: FirstChatbotRequest | SelectMainTopicRequest | SelectionNegativeRequest) -> dict[str, Any]:
    """내부 Request 모델 → 챗봇 API가 기대하는 flat body."""
    base = {"thread_id": req.thread_id, "action": req.action}
    if isinstance(req, FirstChatbotRequest):
        base["query"] = req.data.query
        base["document"] = req.data.document
        base["json_document"] = req.data.json_document
    elif isinstance(req, SelectMainTopicRequest):
        base["topic_id"] = req.data.topic_id
    elif isinstance(req, SelectionNegativeRequest):
        base["negative_id"] = req.data.negative_id
    return base