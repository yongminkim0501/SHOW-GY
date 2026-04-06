from typing import Annotated, Any, Literal

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class RouteDecision(BaseModel):
    classification: Literal["FIRST", "EXCEPTION"] = Field(
        default="EXCEPTION",
        description="사용자 쿼리에 기반한 라우팅 결과",
    )


class LangGraphState(BaseModel):
    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)
    is_session_init: bool = Field(default=False)
    ai_generated_title: str = Field(default="")
    style_profile: str = Field(default="")

    html_list: list[dict] = Field(default_factory=list)
    document: str = Field(default="")
    query: str = Field(default="")
    last_hash: str = Field(default="")

    input_docs_check: bool = Field(default=False)
    input_docs: str = Field(default="")
    input_check: bool = Field(default=False)
    f_word_check: bool = Field(default=False)

    action: str = Field(default="")
    classification: str = Field(default="")
    approve_user: str = Field(default="")
    main_topic: str = Field(default="")
    selected_topic_id: str = Field(default="")
    selected_negative_id: str = Field(default="")

    redis_original_key: str = Field(default="")
    negative_sentence_list: list[dict] = Field(default_factory=list)

    response_type: str = Field(default="")
    final_response: Any = Field(default=None)
    final_edit_response: Any = Field(default=None)

    use_internal_llm: bool = Field(default=False)
    fallback_reason: str = Field(default="")

    class Config:
        arbitrary_types_allowed = True


class MainTopicState(BaseModel):
    main_topic: list[str] = Field(default_factory=list)
    query: str = Field(default="")

    input_docs_check: bool = Field(default=False)
    input_docs: list[dict] = Field(default_factory=list)
    has_input_docs: bool = Field(default=False)

    search_query: str = Field(default="")
    redis_original_id: str = Field(default="")
    final_response: list = Field(default_factory=list)

    class Config:
        arbitrary_types_allowed = True


class NegativeState(BaseModel):
    redis_original_id: str = Field(default="")
    main_topic: str = Field(default="")
    negative_sentence_list: list[dict] = Field(default_factory=list)
    final_response: Any = Field(default=None)

    class Config:
        arbitrary_types_allowed = True


class EditState(BaseModel):
    redis_original_key: str = Field(default="")
    negative_sentence_list: list[dict] = Field(default_factory=list)
    final_edit_response: Any = Field(default=None)
    style_profile: str = Field(default="")
    use_internal_llm: bool = Field(default=False)
    fallback_reason: str = Field(default="")

    class Config:
        arbitrary_types_allowed = True


class ExceptionState(BaseModel):
    previous_action: str = Field(default="")
    exception_query: str = Field(default="")
    input_check: bool = Field(default=True)
    f_word_check: bool = Field(default=False)
    err_msg: str = Field(default="")
    style_profile: str = Field(default="")
    html_list: list[dict] = Field(default_factory=list)

    class Config:
        arbitrary_types_allowed = True
