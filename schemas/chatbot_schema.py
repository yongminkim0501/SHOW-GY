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