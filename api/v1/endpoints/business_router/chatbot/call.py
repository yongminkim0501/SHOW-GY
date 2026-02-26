import traceback

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from api.v1.depends import get_chatbot_service, get_current_user
from models import User
from schemas import ChatbotCallRequest, FollowUpCallRequest
from schemas.chatbot_schema import ChatbotExceptionData
from service.chatbot.chatbot_service import ChatBotService

router = APIRouter()

@router.get("/call/chatbot/{document_id}")
async def get_chatbot_response_list(
        document_id:str,
        user: User = Depends(get_current_user),
        chatbot_service: ChatBotService = Depends(get_chatbot_service)
):
    return await chatbot_service.get_response_list(user_id = user.user_id, document_id = document_id)

@router.post("/call/astream")
async def call_llm_astream(
    request: ChatbotCallRequest,
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
    session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)"),
):
    return await chatbot_service.astream_request_llm(
        session_id=session_id,
        query=request.query,
        document_html=request.document,
        user_id=current_user.user_id,
    )

@router.post("/call")
async def call_llm_follow_up(
    request: FollowUpCallRequest,
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
    session_id: str = Query(..., description="첫 요청 스트림에서 받은 session_id"),
):
    """후속 액션: 주제 선택(selection_main_topic), 부정문 선택(selection_negative_topic). 같은 session_id로 이어짐."""
    try:
        return await chatbot_service.request_llm_follow_up(
            session_id=session_id,
            action=request.action,
            user_id=current_user.user_id,
            topic_id=request.topic_id,
            negative_id=request.negative_id,
        )
    except Exception as e:
        err_msg = str(e).strip() or "후속 요청 처리 중 오류가 발생했습니다."
        print(f"[chatbot/call] 후속 요청 예외: {type(e).__name__}: {e}\n{traceback.format_exc()}")
        return JSONResponse(
            status_code=200,
            content={
                "status": "error",
                "response_type": "exception",
                "data": ChatbotExceptionData(
                    final_response=err_msg,
                    exception_final_response=err_msg,
                ).model_dump(),
                "message": err_msg,
                "title": "",
            },
        )