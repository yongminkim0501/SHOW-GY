from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.repos import get_document_as_sentence_list
from chatbot.langchain_service.tools import edit_tool_by_negative_sentence_not_reason, get_original_data
from chatbot.states.state import EditState


# 1. 노드 함수를 async def로 변경
async def edit_node_by_negative_main_topic(state: EditState, config: RunnableConfig):
    print("edit_서브 그래프의 edit_node_by_negative_main_topic 노드 진입 ")
    redis_client = config["configurable"].get("redis_client")

    print(f"edit_state의 적용 여부 확인 {state}")
    # 2. Redis 데이터 조회 도구를 비동기(await)로 호출
    original_document_list: List[str] = await get_document_as_sentence_list(
        redis_key = state.redis_original_key,
        redis_client = redis_client
    )
    print(f"edit_node의 original_document_list : {original_document_list}")
    negative_data = state.negative_sentence_list
    print(f"edit_node의 negative_data : {negative_data}")
    edit_document_list: List[dict] = await edit_tool_by_negative_sentence_not_reason(
        original_document_list=original_document_list,
        negative_data=negative_data
    )
    print(f"edit_node의 edit_document_list: {edit_document_list}")
    update_data = {
        "edit_document_list": edit_document_list,
        "final_edit_response": edit_document_list
    }

    return update_data

