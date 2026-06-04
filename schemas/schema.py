from typing import List, Optional, Dict, Any, Literal
from enum import Enum
from pydantic import BaseModel, Field

class LLMResponse(BaseModel):
    status: str
    response_type: Optional[str] = None  # 응답 타입: "selection_main_topic", "negative_selection", "final_edit", "exception"
    data: Any  # 나중에 구체적인 형태로 변환 필요 dict? # str?
    message: Optional[str] = None  # 예외 메시지 등
    title: Optional[str] = ""  # 최초 시행 시에만, 업데이트 되고 나머지는 "" -> 빈 문자열 일때는 업데이트 x

class Ban_type(Enum):
    WORD = "word"
    CONTEXT = "context"

class BanListResponse(BaseModel):
    type: Ban_type
    bans_list: List[str]

class CheckBanListResponse(BaseModel):
    ban_word: Optional[List[str]] = Field(default=None)
    ban_context: Optional[List[str]] = Field(default=None)


class DeltaPayload(BaseModel):
    ops: List[Dict[str, Any]] = Field(default_factory=list)


class DocumentPayload(BaseModel):
    delta: Optional[DeltaPayload] = None
    text_preview: Optional[str] = None


class CursorRange(BaseModel):
    index: int = 0
    length: int = 0


class CursorPayload(BaseModel):
    range: CursorRange = Field(default_factory=CursorRange)
    format: Dict[str, Any] = Field(default_factory=dict)


class ContextPayload(BaseModel):
    before_text: str = ""
    selected_text: str = ""
    after_text: str = ""


class InsidePayload(BaseModel):
    table: bool = False
    code: bool = False
    math: bool = False


class CapabilitiesPayload(BaseModel):
    allowed_formats: List[str] = Field(default_factory=list)
    can_patch_delta: bool = False
    can_insert_embed: bool = False

class ChatRequest(BaseModel):
    # legacy flow
    thread_id: Optional[str] = None  # user_id
    mode: Optional[Literal["chat", "editor"]] = None
    action: Optional[str] = None

    query: Optional[str] = None
    document: Optional[str] = None  # 원본 HTML 문서
    delta_document: Optional[Dict[str, Any]] = None  # Quill Delta {"ops": [...]} — develop simple_handlers 호환용
    json_document: Optional[List[Dict[str, Any]]] = None  # 파싱된 트리 구조 (Quill HTML 파싱 결과)
    topic_id: Optional[str] = None
    negative_id: Optional[str] = None
    style_profile: Optional[str] = None  # 승인자 누적 스타일 가이드
    ban_word_list: Optional[List[str]] = None  # 팀장 등록 금칙어
    ban_context: Optional[Any] = None  # 팀장 지정 금칙 문맥
    team_rule: Optional[Dict[str, Any]] = None  # 팀장 명시 규칙 (paragraph_structure/response_format/formality_level/sentence_length)
    approver_id: Optional[str] = None  # 승인자(팀장) user_id — 평가 도구의 기준 프로필 조회용 (백엔드 passthrough)

    # 챗봇 입력창에 첨부한 참고 문서 텍스트 (backend 가 이미 PDF/text 추출 완료)
    input_docs: Optional[str] = None
    # 첨부 문서의 역할 — 'template' (구조/양식만 차용) 또는 'content' (본문으로 통째 교체).
    # frontend 가 첨부 직후 사용자에게 라디오로 선택받음.
    input_docs_kind: Optional[Literal["template", "content"]] = None

    # editor-delta flow (schema v1.0/v1.1)
    schema_version: Optional[Literal["1.0", "1.1"]] = None
    intent: Optional[str] = None
    user_request: Optional[str] = None
    doc: Optional[DocumentPayload] = None
    cursor: Optional[CursorPayload] = None
    context: Optional[ContextPayload] = None
    inside: Optional[InsidePayload] = None
    capabilities: Optional[CapabilitiesPayload] = None

class FlatNode(BaseModel):
    id: str
    type: str
    content: Optional[str] = None
    attrs: Optional[Dict[str, Any]] = None
    parent_id: Optional[str] = None
    child_ids: List[str] = Field(default_factory=list)

class DocumentMetadata(BaseModel):
    root_order: List[str]
    doc_id: str
