from typing import Literal, List, Any, Dict, Annotated
from pydantic import BaseModel, Field

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class RouteDecision(BaseModel):
    """사용자 쿼리에 기반한 라우팅 결정."""
    classification: Literal["FIRST","EXCEPTION"] = Field(
        default="EXCEPTION",
        description="사용자 쿼리가 해당하는 정확한 분류 유형."
    )

class LangGraphState(BaseModel):
    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)
    is_session_init: bool = Field(default=False)
    ai_generated_title : str = Field(default="")

    html_list : list[dict] = Field(default_factory=list)
    query : str = Field(default="")
    last_hash : str = Field(default="")

    input_docs_check : bool = Field(default=False)
    input_docs : str = Field(default="")

    input_check : bool = Field(default=False)
    f_word_check : bool = Field(default=False)

    action : str = Field(default="")
    classification : str = Field(default="")
    approve_user : str = Field(default="")
    main_topic : str = Field(default="")
    selected_topic_id : str = Field(default="")  # 주제문 선택 시 설정 → 부정문 단계에서 main_topic 추출용

    redis_original_key : str = Field(default="")

    response_type : str = Field(default="")
    final_response : Any = Field(default=None)
    final_edit_response : Any = Field(default=None)  # 편집 서브그래프 결과 유지용 (스키마에 없으면 LangGraph 병합 시 무시됨)

    class Config:
        arbitrary_types_allowed = True

class MainTopicState(BaseModel):
    main_topic : list[str] = Field(default_factory=list)
    query : str = Field(default = "")

    input_docs_check : bool = Field(default=False)
    input_docs : list[dict] = Field(default_factory=list)
    has_input_docs : bool = Field(default=False)

    search_query:str = Field(default = "")

    redis_original_id: str = Field(default = "")

    final_response : list = Field(default_factory = list)
    class Config:
        arbitrary_types_allowed = True

class NegativeState(BaseModel):
    redis_original_id: str = Field(default = "")
    main_topic: str = Field(default = "")
    negative_sentence_list : list[dict] = Field(default_factory=list)
    # 부정문 선정 결과: check_main_topic_node 반환값 유지용 (스키마에 없으면 LangGraph 병합 시 무시됨)
    final_response: Any = Field(default=None)

    class Config:
        arbitrary_types_allowed = True

class EditState(BaseModel):
    redis_original_key: str = Field(default="")
    negative_sentence_list: list[dict] = Field(default_factory=list)
    final_edit_response: list[dict] = Field(default_factory=list)

    class Config:
        arbitrary_types_allowed = True

class ExceptionState(BaseModel):
    previous_action: str = Field(default="")
    exception_query: str = Field(default="")
    input_check : bool = Field(default = True)
    f_word_check : bool = Field(default = False)
    err_msg : str = Field(default = "")

    class Config:
        arbitrary_types_allowed = True