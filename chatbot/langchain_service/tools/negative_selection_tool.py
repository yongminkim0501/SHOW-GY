from typing import List

from chatbot.config.llm import fast_model
from chatbot.prompts.prompt import negative_selelction_prompt
from chatbot.langchain_service.repos.redis_common_repo import get_all_document_by_sentence_list

def get_original_data(redis_original_key : str, redis_client):
    return get_all_document_by_sentence_list(key = redis_original_key, redis_client=redis_client)

def check_document_by_main_topic(main_topic: str, original_document: List[str])->dict:
    prompt = negative_selelction_prompt
    chain = prompt | fast_model
    '''
    llm_request 구조
    [전체 문서]
         {original_document}
        
    [주제문]
         {main_topic}
         
    llm_response 구조
    {
           "negative_id": ["부정문의 인덱스 번호",]
           "negative_sentence": ["부정문의 실제 문장",]
           "negative_reason": ["부정문의 선택 이유",]
    }
    '''
    llm_response = chain.ainvoke({
        "original_document": original_document,
        "main_topic": main_topic
    })
    return llm_response