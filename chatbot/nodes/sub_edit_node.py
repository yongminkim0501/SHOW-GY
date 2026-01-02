from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.tools.edit_tool import edit_tool_by_negative_sentence_not_reason
from chatbot.langchain_service.tools.negative_selection_tool import get_original_data
from chatbot.states.state import EditState

def edit_node_by_negative_main_topic(state: EditState, config = RunnableConfig):
    redis_client = config["configurable"].get("redis_client")
    original_document_list : List[str] = get_original_data(
        redis_original_key = state.get("redis_original_key"),
        redis_client = redis_client
    )
    edit_document_list: List[dict] = edit_tool_by_negative_sentence_not_reason(original_document_list=original_document_list, negative_data = state.get("negative_data"))
    update_data = {
        "final_edit_response" : edit_document_list
    }
    return update_data