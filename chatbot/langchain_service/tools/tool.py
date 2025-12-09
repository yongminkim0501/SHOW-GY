from typing import Any

from chatbot.config.llm import fast_model
from chatbot.states.state import LangGraph_State
from chatbot.prompts.prompt import topic_prompt
from core.exceptions import ChainRunningError
from core.interface import AbstractLLMRepository, AbstractCacheClient
from core.security import create_unique_key
from core.config import Settings
from schemas.schema import Check_Ban_List_Response, TopicExtraction


def saver_tool(state: LangGraph_State, repo: AbstractLLMRepository) -> dict:
    # 예시 코드
    # 실제 구현 방식을 예시로 들어놓은 코드 -> 무시
    return {"status": "saved"}

def save_data_in_redis(document:str, redis_client: AbstractCacheClient)->Any:
    # redis에 데이터 저장 위한 함수 (툴)
    redis_unique_key = create_unique_key(document)
    redis_client.save_redis_data(key=redis_unique_key, data=document, exp=Settings.EXPIRY_TIME_SECONDS)
    return redis_unique_key

def extract_topic(query:str,redis_key: str, redis_client: AbstractCacheClient)->TopicExtraction:
    # 주제문 추출 하기 위한 함수 (툴)
    # 예외 처리에 대해서 분리 필요
    llm_with_structure = fast_model.with_structured_output(TopicExtraction)
    document = redis_client.get_redis_data(key = redis_key)
    topic_chain = topic_prompt | llm_with_structure

    response = topic_chain.invoke({
        "document_text": document,
        "full_query": query
    })
    return response

def check_ban_list(user_name:str, repo: AbstractLLMRepository)-> Check_Ban_List_Response:
    ban_data = repo.get_ban_list(user_name=user_name)
    # 여기서는 ban_list는 그냥 불러오고 ban_type을 통해 확인하였으나 ban 테이블 자체를 나눌 수도 있음
    if ban_data.type == "word":
        ban_word = ban_data.bans_list

    elif ban_data.type == "context":
        ban_context = ban_data.bans_list

    return Check_Ban_List_Response(
        ban_word = ban_word, # If, elif를 사용하였기 때문에 참조 전 할당 가능성에 대해서 주의문 띄움, 실제로는 None으로 처리 가능하기 때문에 일단 무시
        ban_context = ban_context
    )