"""
주제문 5개 생성 도구.

검색 API(Google CSE / Naver / Jina Reader / Jina Reranker)를 호출하므로 느림(수십 초~분).
사용자가 명시적으로 '주제문 추출', '주제 분석', '주제문 5개 만들어줘' 같이 요청한 경우에만 호출.
"""
import logging
from typing import Annotated
from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_main_topic_selection_workflow import sub_selection_topic_graph
from chatbot.langchain_service.tools.tool import first_start_call

logger = logging.getLogger(__name__)


@tool
async def generate_topics_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    config: RunnableConfig,
) -> Command:
    """사용자가 '주제문 추출/생성', '주제 분석', '주제문 5개 만들어' 같이 *명시적으로*
    주제문 추출을 요청한 경우에만 호출한다.

    경고: 외부 검색 API 를 다 도는 비싼 도구. 자유 평가/분석은 flex_document_tool 사용.
    """
    # 기존 메인 그래프의 light_weight_llm_node 가 했던 일을 여기서 처리:
    # html_list 를 redis 에 저장하고 redis_original_key 를 받아 sub_graph 입력으로 전달.
    redis_client = (config.get("configurable") or {}).get("redis_client") if config else None
    thread_id = (config.get("configurable") or {}).get("thread_id", "") if config else ""
    redis_original_key = state.redis_original_key or ""

    if state.html_list and redis_client:
        try:
            _last_hash, redis_original_key = await first_start_call(
                last_hash=state.last_hash or "",
                doc_id=thread_id,
                document=state.html_list,
                redis_client=redis_client,
            )
        except Exception as e:
            logger.warning(f"[generate_topics_tool] first_start_call 실패 (계속 진행): {e}")

    logger.warning(
        "[GENERATE-TOPICS-DEBUG] html_list_len=%s redis_key=%r style_directive_len=%s",
        len(state.html_list or []),
        redis_original_key,
        len(state.style_directive or ""),
    )

    sub_input = {
        "main_topic": [],
        "query": state.query or "",
        "input_docs_check": bool(state.input_docs_check),
        "input_docs": [],
        "has_input_docs": bool(state.input_docs_check),
        "search_query": "",
        "redis_original_id": redis_original_key,
        "final_response": [],
        "reference_sources": [],
        "style_directive": state.style_directive or "",
    }
    # sub_graph 안 노드들이 config["configurable"] 에서 redis_client / db 를 꺼낸다.
    # 부모 그래프의 config 를 그대로 전달.
    sub_result = await sub_selection_topic_graph.ainvoke(sub_input, config=config)

    topics = sub_result.get("final_response") or sub_result.get("main_topic") or []
    references = sub_result.get("reference_sources") or []

    return Command(
        update={
            "messages": [
                ToolMessage(f"주제문 {len(topics)}개 생성", tool_call_id=tool_call_id, name="generate_topics_tool")
            ],
            "response_type": "selection_main_topic",
            "final_response": topics,
            "reference_sources": references,
            # 다음 턴(find_negatives_tool) 이 같은 thread state 에서 이걸 보고 sub_graph 진입.
            "redis_original_key": redis_original_key,
        },
        goto="unified_response_node",
    )
