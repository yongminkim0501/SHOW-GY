from typing import Any, Optional, List, Dict, Literal

from pydantic import BaseModel, Field, model_validator

class ChatbotMainTopicData(BaseModel):
    """response_type == "selection_main_topic" 일 때 data."""
    final_response: List[Dict[str, Any]] = Field(default_factory=list)
    # 검색 엔진(Google/Naver/Jina) 결과 — 프론트 참고자료 탭용
    reference_sources: List[Dict[str, Any]] = Field(default_factory=list)

class ChatbotNegativeSelectionData(BaseModel):
    """부정문 선택 관련 데이터 모델 (프론트 스펙: data 직접 필드)"""
    negative_sentence_list: List[Any] = Field(default_factory=list)
    negative_id_list: List[Any] = Field(default_factory=list)
    negative_sentence_reason: List[Any] = Field(default_factory=list)
    highlighted_delta: Dict[str, Any] = Field(default_factory=dict)

class ChatbotFinalEditData(BaseModel):
    """최종 편집 데이터 모델 — Delta 형식으로 응답"""
    final_response: Dict[str, Any] = Field(default_factory=dict)
    removed_sentences: List[str] = Field(default_factory=list)
    edited_sentences: List[Dict[str, Any]] = Field(default_factory=list)
    # 팀장 스타일 적용 트리거 시 — 프론트가 quill.formatText로 즉시 적용
    # 예: {"font": "NanumGothic", "lineHeight": "1.6"}
    format_hints: Optional[Dict[str, Any]] = None
    # 시각 메타 (PDF 내보내기 시 적용용) — 프론트가 안내 메시지에만 사용
    pdf_style_hint: Optional[Dict[str, Any]] = None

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
    # 새 intent — 단순 LLM 응답
    "summary",       # 문서 요약
    "qa",            # 문서 질의응답
    "general_chat",  # 일반 대화 (인사, 도움말 등)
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

    # 챗봇 입력창에 첨부한 추가 참고 문서 (이미 backend 가 PDF/text 추출한 결과 텍스트)
    input_docs: Optional[str] = None
    # 첨부 문서 역할 — 'template'(구조만 차용) | 'content'(본문으로 통째 교체).
    # frontend 첨부 직후 사용자가 라디오로 선택.
    input_docs_kind: Optional[str] = None

    # 팀장 명시 규칙 (paragraph_structure/formality_level/sentence_length/response_format 등)
    # ApproverPreference.accumulated_data.team_rule 에서 hydrate_request_context 가 자동 주입.
    team_rule: Optional[Dict[str, Any]] = None

    # 승인자(팀장) user_id — AI 평가 도구가 기준 프로필 조회에 사용 (hydrate_request_context 가 주입).
    approver_id: Optional[str] = None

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
        # 새 simple intents: query만 필수
        if self.action in ("summary", "qa", "general_chat") and not self.query:
            raise ValueError(f"action이 {self.action}일 때 query는 필수입니다.")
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