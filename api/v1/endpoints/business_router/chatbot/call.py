from fastapi import APIRouter, status, Depends, Query

from api.v1.depends import *
from schemas.chatbot_schema import *
from models import User
from service.chatbot.chatbot_service import request_llm

router = APIRouter(tags=["챗봇"])

@router.post("/chatbot/call", response_model=ChatbotResponse, status_code=status.HTTP_200_OK)
async def call_llm(
        chatbot_request : ChatbotRequest,
        document_service : DocumentService = Depends(get_document_service),
        current_user: User = Depends(get_current_user)
):
    return await request_llm(
        query=chatbot_request.query,
        document_service = document_service,
        document_html=chatbot_request.document,
        user_id = current_user.user_id
    )

@router.post("/chatbot/call/astream")
async def call_llm_astream(
        chatbot_request: ChatbotRequest,
        chatbot_service: ChatBotService = Depends(get_chatbot_service),
        current_user: User = Depends(get_current_user),
        session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)"),
):
    return await chatbot_service.astream_request_llm(
        session_id=session_id,
        query=chatbot_request.query,
        document_html=chatbot_request.document,
        user_id=current_user.user_id,
    )