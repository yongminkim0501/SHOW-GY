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
    data: str | None = None
    query : str | None = None
    approve_user : str | None = None # 현재는 사용 x
    redis_original_key : str | None = None
    redis_tagged_key : str | None = None # 보류 -> 하위에 final_response가 저 기능을 대신하는 느낌
    iteration_count : int = 0 # 지금 당장은 사용할 이유가 없음, 어떠한 이유에서 반복 검색 혹은 무한 루프 빠질 수 있는 구조가 있다면 거기서 사용해야함 (메인 그래프 일반 루프용. dispatcher_iterations 와는 별도)
    extract_topic : str | Any | None = None # extract_topic을 일부 상태에서 final_response로 대체하는 느낌이 있어서 보류
    classification : str | None = "first" # dispatcher 에서 필요
    selection_bool : bool = False
    selection : str | None = "" # 이게 굳이 selection한 주제문을 가져올 필요 없이, 문장의 번호로 유지하는 게 맞지 않나
    final_response : Any | None = None
    exception_next_action : Literal["RESTART", "EDIT", "GENERAL"] | None = None # Exception 노드에서 결정된 다음 행동
    # [추가] Dispatcher가 판단한 경로를 저장할 필드
    # (first, second, exception 중 하나의 값을 가짐)
    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)
    is_session_init: bool = Field(default=False)
    ai_generated_title : str = Field(default="")
    style_profile: str = Field(default="", description="VectorDB/RDB에서 검색된 스타일/참조 정보")

    html_list : list[dict] = Field(default_factory=list)
    query : str = Field(default="")
    last_hash : str = Field(default="")

    input_docs_check : bool = Field(default=False)
    input_docs : str = Field(default="")
    input_docs_kind : str = Field(default="")  # 'template' | 'content' | '' — frontend 첨부 시 사용자가 선택
    document : str = Field(default="")  # 원본 HTML (sevice.py:initial_state가 채움. state_exchange_node가 fallback으로 사용)

    input_check : bool = Field(default=False)
    f_word_check : bool = Field(default=False)
    ban_word_check : bool = Field(default=False)  # 팀장 금칙어 포함 여부
    ban_word_list : List[str] = Field(default_factory=list)  # 백엔드로부터 전달받은 금칙어
    ban_context : Any = Field(default=None)  # 백엔드로부터 전달받은 금칙 문맥
    team_rule : Dict[str, Any] = Field(default_factory=dict)  # 팀장 명시 규칙 (paragraph/response/formality/sentence)
    approver_id : str = Field(default="")  # 승인자(팀장) user_id — 평가 도구가 기준 프로필 DB 조회에 사용
    apply_team_style : bool = Field(default=False)  # style_intent_node가 "팀장 스타일 적용" 의도 감지하면 True
    style_directive : str = Field(default="")  # 시스템 프롬프트에 박을 자연어 가이드 (style_intent_node가 생성)
    ban_violation : Dict[str, Any] = Field(default_factory=dict)  # ban_check_node 결과 (matched_words / matched_contexts / masked_response)

    action : str = Field(default="")
    classification : str = Field(default="")
    approve_user : str = Field(default="")
    main_topic : str = Field(default="")
    selected_topic_id : str = Field(default="")  # 주제문 선택 시 설정 → 부정문 단계에서 main_topic 추출용
    selected_negative_id : str = Field(default="")  # 사용자가 고른 부정문 ID (다중일 경우 "1,3,5" 쉼표 구분)

    redis_original_key : str = Field(default="")

    response_type : str = Field(default="")
    final_response : Any = Field(default=None)
    final_edit_response : Any = Field(default=None)  # 편집 서브그래프 결과 유지용 (스키마에 없으면 LangGraph 병합 시 무시됨)
    removed_sentences : list[str] = Field(default_factory=list)  # 편집 시 삭제된 문장 목록 (백엔드에서 Delta 서지컬 삭제용)
    reference_sources : list[dict] = Field(default_factory=list)  # 검색 엔진 결과 (참고자료 탭용)
    feedback_items : list[dict] = Field(default_factory=list)  # dispatcher 평가/약점 응답에서 추출한 항목 (피드백 탭용)

    # 🆕 통합 LangGraph 추가 필드
    domain_in_scope: bool = False        # domain_guard 판정 결과
    dispatcher_iterations: int = 0       # dispatcher_agent ⇌ tool_node 루프 안전 카운터 (max=5). iteration_count 와는 별도
    revised_document: str = ""           # apply_last_suggestion_tool 결과. frontend Quill 에 통째 적용
    previous_document: str = ""          # apply 직전의 본문 백업 (diff_summary_tool 용)
    document_raw: str = ""               # apply 백업/undo 용 — frontend 가 보낸 원본 HTML (양식 정보 포함). state.document 는 plaintext 라 양식 손실됨
    plan: str = ""                       # plan_node 가 생성한 사용자 의도 + 처리 계획 (dispatcher system prompt 컨텍스트)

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
    # 검색 엔진(Google/Naver/Jina)에서 가져온 참고자료 URL 목록 — 프론트 참고자료 탭용
    reference_sources: list[dict] = Field(default_factory=list)
    style_directive : str = Field(default="")  # 메인 → 서브 전달용 팀장 가이드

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
    removed_sentences: list[str] = Field(default_factory=list)
    style_profile: str = Field(default="")
    style_directive: str = Field(default="")  # 메인 → 서브 전달용 팀장 가이드
    use_internal_llm: bool = Field(default=False)
    fallback_reason: str = Field(default="")

    class Config:
        arbitrary_types_allowed = True

class ExceptionState(BaseModel):
    previous_action: str = Field(default="")
    exception_query: str = Field(default="")
    input_check : bool = Field(default = True)
    f_word_check : bool = Field(default = False)
    err_msg : str = Field(default = "")
    style_profile: str = Field(default="")
    html_list: list[dict] = Field(default_factory=list)

    class Config:
        arbitrary_types_allowed = True
