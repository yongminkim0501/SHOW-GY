from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.depends import get_db_repo
from chatbot.workflows.workflow import app as langgraph_app
from chatbot.core.interface import AbstractLLMRepository

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm")
async def large_language_model_call(query: str,
                                    db_repo: Annotated[AbstractLLMRepository,
                                    Depends(get_db_repo)]
                                    ):
    initial_state = {"query": query, ...}

    # ⭐️⭐️⭐️ 주입된 db_repo 객체를 LangGraph 실행 시점에 전달합니다. ⭐️⭐️⭐️
    final_state = langgraph_app.invoke(
        initial_state,
        config={
            # LangGraph에게 'repo'라는 이름으로 db_repo 객체를 넘겨줍니다.
            "recursion_limit": 50,
            "configurable": {
                "repo": db_repo
            }
        }
    )

    return {"status": "success", "data": final_state}