from chatbot.workflows.workflow import app as langgraph_app
from schemas.schema import LLMResponse

def llm_response(query: str, data: str | None, redis_client, db):
    initial_state = {
        "data": data,
        "query": query,
        "iteration_count": 0,
    }
    final_state = langgraph_app.invoke(
        initial_state,
        config={
            "recursion_limit": 50,
            "configurable": {
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = final_state
    )

def five_main_topic_llm_response(query: str, data:str | None, redis_client, db):
    initial_state = {
        "data": data,
        "query": query,
        "iteration_count": 0,
    }
    final_state = langgraph_app.invoke(
        initial_state,
        config={
            "recursion_limit": 10,
            "configurable": {
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = final_state
    )