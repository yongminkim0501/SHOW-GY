from chatbot.states.state import LangGraph_State
from chatbot.core.interface import AbstractLLMRepository

def saver_tool(state: LangGraph_State, repo: AbstractLLMRepository) -> dict:
    # LangGraph가 이 함수를 실행할 때 'repo' 인수에 주입된 객체가 들어옵니다.
    repo.save_response(state["answer"])
    return {"status": "saved"}