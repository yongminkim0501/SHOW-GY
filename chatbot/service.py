from chatbot.workflows.workflow import app as langgraph_app
from schemas.schema import LLM_Response


def llm_response(data: str, query: str, redis_client, db_repo):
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
                "repo": db_repo
            }
        }
    )
    return LLM_Response(
        status = "success",
        data = final_state
    )


'''
랭 그래프 라는 게 있어서 -> 아셔야 합니다 / 랭체인 -> 공식문서 + 제미나이

'''