from typing import List

from chatbot.config.llm import fast_model
from chatbot.prompts.prompt import negative_selelction_prompt
from chatbot.langchain_service.repos.redis_common_repo import get_all_document_by_sentence_list

def get_original_data(redis_original_key : str, redis_client):
    return get_all_document_by_sentence_list(key = redis_original_key, redis_client=redis_client)

def check_document_by_main_topic(main_topic: str, original_document: List[str]):
    prompt = negative_selelction_prompt
    chain = prompt | fast_model

    llm_response = chain.ainvoke({

    })