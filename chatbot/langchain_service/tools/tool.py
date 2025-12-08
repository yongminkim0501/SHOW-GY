from typing import Any

from chatbot.config.llm import fast_model
from chatbot.states.state import LangGraph_State
from chatbot.prompts.prompt import topic_prompt
from core.interface import AbstractLLMRepository, AbstractCacheClient
from core.security import create_unique_key
from core.config import Settings

def saver_tool(state: LangGraph_State, repo: AbstractLLMRepository) -> dict:
    # LangGraph가 이 함수를 실행할 때 'repo' 인수에 주입된 객체가 들어옵니다.
    # 예시 형태이며 이와 같은 형태로 구현해야함
    repo.save_response(state["answer"])
    return {"status": "saved"}

def save_data_in_redis(document:str, redis_client: AbstractCacheClient)->Any:
    redis_unique_key = create_unique_key(document)
    redis_client.save_redis_data(key=redis_unique_key, data=document, exp=Settings.EXPIRY_TIME_SECONDS)
    return redis_unique_key, True

def extract_topic(redis_key: str, redis_client: AbstractCacheClient)->dict:
    document = redis_client.get_redis_data(key = redis_key)
    topic_chain = topic_prompt | fast_model
    response = topic_chain.invoke({"input": document})

    return {"extract_topic_sentence": response}

