from typing import Any, Optional, List, Dict, Union, Literal
from pydantic import BaseModel, Field, model_validator

# --- 1. Quill Delta 구조 ---
class DeltaOp(BaseModel):
    insert: Union[str, Dict[str, Any]]
    attributes: Optional[Dict[str, Any]] = None

class QuillDelta(BaseModel):
    ops: List[DeltaOp]

# --- 2. 응답 데이터 상세 모델들 ---
class ChatbotMainTopicData(BaseModel):
    final_response: List[Dict[str, Any]] = Field(default_factory=list)

class ChatbotNegativeSelectionData(BaseModel):
    final_response: Dict[str, Any] = Field(default_factory=dict)
    negative_id_list: List[Any] = Field(default_factory=list)
    negative_id: List[Any] = Field(default_factory=list)
    negative_sentence_list: List[Any] = Field(default_factory=list)
    negative_sentence_reason: List[Any] = Field(default_factory=list)
    highlighted_html: str = ""  # 하위 호환
    highlighted_delta: Optional[Dict[str, Any]] = None  # Quill Delta(ops) — 문서 소통용

class ChatbotFinalEditData(BaseModel):
    final_response: Union[str, Dict[str, Any]] = ""  # str(하위호환) 또는 Quill Delta {"ops": [...]}

class ChatbotExceptionData(BaseModel):
    final_response: Any = None
    exception_final_response: Any = None

# --- 3. 통합 응답 규격 (질문하신 ChatbotResponse) ---
class ChatbotResponse(BaseModel):
    status: str = "success"
    response_type: str
    data: Union[
        ChatbotMainTopicData,
        ChatbotNegativeSelectionData,
        ChatbotFinalEditData,
        ChatbotExceptionData,
        Dict[str, Any]
    ]
    message: Optional[str] = None
    title: str = ""

# --- 4. 통합 요청 규격 ---
class ChatbotCallRequest(BaseModel):
    action: Literal["first", "selection_main_topic", "selection_negative_topic", "edit_document"]
    thread_id: Optional[str] = None
    query: Optional[str] = None
    document: Optional[str] = None
    delta_document: Optional[QuillDelta] = None
    topic_id: Optional[str] = None
    negative_id: Optional[str] = None

    def to_payload(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)