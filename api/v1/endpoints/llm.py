from fastapi import APIRouter, Depends, status

from api.v1.depends import get_db, get_redis_client
from chatbot.service import llm_response
from schemas.schema import LLM_Response

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm", response_model = LLM_Response, status_code = status.HTTP_200_OK)
async def large_language_model_call(
        query: str,
        db: Depends(get_db),
        redis_client: Depends(get_redis_client),
):
    return llm_response(query = query, redis_client = redis_client, db = db, data=None)