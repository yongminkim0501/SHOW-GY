from typing import Any, Optional, List, Dict, Literal

from pydantic import BaseModel, Field, model_validator

class ChatbotMainTopicData(BaseModel):
    """response_type == "selection_main_topic" 일 때 data."""
    final_response: List[Dict[str, Any]] = Field(default_factory=list)

class ChatbotNegativeSelectionData(BaseModel):
    """부정문 선택 관련 데이터 모델 (프론트 스펙: data 직접 필드)"""
    negative_sentence_list: List[Any] = Field(default_factory=list)
    negative_id_list: List[Any] = Field(default_factory=list)
    negative_sentence_reason: List[Any] = Field(default_factory=list)
    highlighted_delta: Dict[str, Any] = Field(default_factory=dict)

class ChatbotFinalEditData(BaseModel):
    """최종 편집 데이터 모델 — Delta 형식으로 응답"""
    final_response: Dict[str, Any] = Field(default_factory=dict)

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
    session_id: Optional[str] = None

ChatbotAction = Literal[
    "first",
    "selection_main_topic",
    "selection_negative_topic",
    "edit_document",
    "exception",
]

class QuillDelta(BaseModel):
    """Quill Delta 문서 포맷."""
    ops: List[Dict[str, Any]] = Field(default_factory=list)


class ChatbotCallRequest(BaseModel):
    """챗봇 API 호출용 통합 요청 (한 엔드포인트에서 모든 action 처리)."""
    action: ChatbotAction
    thread_id: Optional[str] = None

    query: Optional[str] = None
    document: Optional[str] = None  # HTML (레거시)
    delta_document: Optional[Dict[str, Any]] = None  # Quill Delta {"ops": [...]}
    json_document: Optional[list[dict[str, Any]]] = None
    topic_id: Optional[str] = None
    negative_id: Optional[str] = None
    style_profile: Optional[str] = None  # 승인자 누적 스타일 가이드
    ban_word_list: Optional[List[str]] = None  # 팀장 등록 금칙어
    ban_context: Optional[Any] = None  # 팀장 지정 금칙 문맥

    def to_payload(self) -> Dict[str, Any]:
        """내부 Request 모델 → AI 서버가 기대하는 flat body."""
        d = self.model_dump(exclude_none=True)
        return d

    @model_validator(mode="after")
    def check_action_fields(self):
        if self.action == "first" and not self.query:
            raise ValueError("action이 first일 때 query는 필수입니다.")
        if self.action == "selection_main_topic" and not self.topic_id:
            raise ValueError("action이 selection_main_topic일 때 topic_id는 필수입니다.")
        if self.action == "selection_negative_topic" and not self.negative_id:
            raise ValueError("action이 selection_negative_topic일 때 negative_id는 필수입니다.")
        return self


# ---------------------------------------------------------------------------
# 에디터 선택 영역 편집 (드래그) 요청/응답
# ---------------------------------------------------------------------------

class EditorCursorRange(BaseModel):
    index: int = 0
    length: int = 0


class EditorCursor(BaseModel):
    range: EditorCursorRange = Field(default_factory=EditorCursorRange)
    format: Dict[str, Any] = Field(default_factory=dict)


class EditorContext(BaseModel):
    before_text: str = ""
    selected_text: str = ""
    after_text: str = ""


class EditorDoc(BaseModel):
    delta: Optional[QuillDelta] = None
    text_preview: Optional[str] = None


class EditorSelectionRequest(BaseModel):
    """프론트 → 백엔드: 드래그 선택 영역 편집 요청."""
    intent: Optional[str] = None
    user_request: str
    doc: Optional[EditorDoc] = None
    cursor: EditorCursor
    context: Optional[EditorContext] = None


FollowUpAction = Literal["selection_main_topic", "selection_negative_topic"]


class FollowUpCallRequest(BaseModel):
    """첫 요청 이후 주제 선택/부정문 선택 시 사용. session_id는 Query로 전달."""
    action: FollowUpAction
    topic_id: Optional[str] = None
    negative_id: Optional[str] = None

    @model_validator(mode="after")
    def check_action_fields(self):
        if self.action == "selection_main_topic" and not self.topic_id:
            raise ValueError("action이 selection_main_topic일 때 topic_id는 필수입니다.")
        if self.action == "selection_negative_topic" and not self.negative_id:
            raise ValueError("action이 selection_negative_topic일 때 negative_id는 필수입니다.")
        return self