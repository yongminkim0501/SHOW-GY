from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.depends import get_db_repo, get_redis_client
from chatbot.workflows.workflow import app as langgraph_app
from core.interface import AbstractLLMRepository, AbstractCacheClient

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm")
async def large_language_model_call(
        query: str,
        db_repo: Annotated[
            AbstractLLMRepository,
            Depends(get_db_repo)
        ],
        redis_client: Annotated[
            AbstractCacheClient,
            Depends(get_redis_client)
        ]
):

    initial_state = {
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

    return {"status": "success", "data": final_state}