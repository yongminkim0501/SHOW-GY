from typing import Any

from chatbot.config.llm import fast_model
from chatbot.states.state import LangGraph_State
from chatbot.prompts.prompt import topic_prompt
from core.exceptions import ChainRunningError
from core.interface import AbstractLLMRepository, AbstractCacheClient
from core.security import create_unique_key
from core.config import Settings

def saver_tool(state: LangGraph_State, repo: AbstractLLMRepository) -> dict:
    # 예시 코드
    # 실제 구현 방식을 예시로 들어놓은 코드 -> 무시
    repo.save_response(state["answer"])
    return {"status": "saved"}

def save_data_in_redis(document:str, redis_client: AbstractCacheClient)->Any:
    redis_unique_key = create_unique_key(document)
    redis_client.save_redis_data(key=redis_unique_key, data=document, exp=Settings.EXPIRY_TIME_SECONDS)
    return redis_unique_key

def extract_topic(redis_key: str, redis_client: AbstractCacheClient)->dict:
    try:
        # 예외 처리에 대해서 조금 더 분리 필요
        document = redis_client.get_redis_data(key = redis_key)
        topic_chain = topic_prompt | fast_model
        response = topic_chain.invoke({"input": document})
        return response
    except ValueError as e:
        raise ChainRunningError(detail=f"데이터 오류: {str(e)}")