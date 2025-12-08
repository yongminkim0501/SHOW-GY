from typing import Annotated

from fastapi import APIRouter, Depends, status

from api.v1.depends import get_db_repo, get_redis_client
from chatbot.service import llm_response
from core.interface import AbstractLLMRepository, AbstractCacheClient
from schemas.schema import LLM_Response

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm", response_model = LLM_Response, status_code = status.HTTP_200_OK)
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
    return llm_response(query = query, redis_client = redis_client, db_repo = db_repo)