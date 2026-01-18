from fastapi import APIRouter, status, Depends

from api.v1.depends import get_current_user
from schemas.chatbot_schema import *
from models import User
from service.chatbot.chatbot_service import request_llm

router = APIRouter(tags=["챗봇"])

@router.post("/chatbot/call", response_model=ChatbotResponse, status_code=status.HTTP_200_OK)
async def call_llm(chatbot_request : ChatbotRequest, current_user: User = Depends(get_current_user)):
    return await request_llm(query=chatbot_request.query, document=chatbot_request.document, user_id = current_user.user_id)