from chatbot.workflows.workflow import app as langgraph_app
from schemas.schema import LLM_Response


def llm_response(data: str | None, query: str, redis_client, db):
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
    return LLM_Response(
        status = "success",
        data = final_state
    )