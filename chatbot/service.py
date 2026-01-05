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
                "thread_id": "test_session_001",
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = final_state
    )

async def next_step_to_topic_selection(topic_id: str, redis_client, db, data:str | None=None):
    await langgraph_app.ainvoke(
        config={
            "recursion_limit": 10,
            "configurable": {
                "thread_id": "test_session_001",
                "topic_id": topic_id,
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = f"message: 다음 스텝으로 진행됩니다."
    )

async def retry_main_topic_service(query: str, redis_client, db):
    await langgraph_app.ainvoke(
        config={
            "recursion_limit": 10,
            "configurable": {
                "thread_id": "test_session_001",
                "query": query,
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = f"message: 주제문 선정을 재시도 합니다."
    )

async def fianl_edit(redis_client, db):
    final_state = await langgraph_app.ainvoke(
        config={
            "recursion_limit": 10,
            "configurable": {
                "thread_id": "test_session_001",
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = final_state.get("final_edit_response")
    )