from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.tools import edit_tool_by_negative_sentence_not_reason, get_original_data
from chatbot.states.state import EditState


# 1. 노드 함수를 async def로 변경
async def edit_node_by_negative_main_topic(state: EditState, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client")

    # 2. Redis 데이터 조회 도구를 비동기(await)로 호출
    original_document_list: List[str] = await get_original_data(
        redis_original_key=state.redis_original_key,
        redis_client=redis_client
    )

    # 3. 문서 수정 도구를 비동기(await)로 호출
    # Pydantic 모델이므로 state.get("negative_data") 대신 속성 직접 접근 권장 (또는 getattr)
    negative_data = getattr(state, "negative_data", None)
    edit_document_list: List[dict] = await edit_tool_by_negative_sentence_not_reason(
        original_document_list=original_document_list,
        negative_data=negative_data
    )

    update_data = {
        "final_edit_response": edit_document_list
    }
    return update_data