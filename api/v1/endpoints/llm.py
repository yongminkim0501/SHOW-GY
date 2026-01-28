from typing import Any

from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, status

from api.v1.depends import get_db_session, get_redis_client

from chatbot.sevice import chatbot_request

from schemas.schema import LLMResponse, ChatRequest

router = APIRouter(tags = ["챗봇"])

@router.post("/chatbot/request", response_model = LLMResponse, status_code = status.HTTP_202_ACCEPTED)
async def llm_request(
        request : ChatRequest,
        redis_client:Any = Depends(get_redis_client),
        db: Session = Depends(get_db_session)
):
    return await chatbot_request(request = request, redis_client = redis_client, db = db)