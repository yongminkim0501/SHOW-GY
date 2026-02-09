from fastapi import APIRouter, Query

from api.v1.depends import *
from schemas import ChatbotCallRequest
from models import User

router = APIRouter(tags=["챗봇"])

@router.post("/chatbot/call/astream")
async def call_llm_astream(
    request: ChatbotCallRequest,  # 통합 요청
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
    session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)"),
):
    return await chatbot_service.astream_request_llm(
        request=request,
        session_id=session_id,
        user_id=current_user.user_id,
    )