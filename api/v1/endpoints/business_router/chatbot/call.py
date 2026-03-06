import traceback
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from api.v1.depends import get_chatbot_service, get_current_user
from models import User
from schemas import ChatbotCallRequest, ChatbotResponse
from schemas.chatbot_schema import ChatbotExceptionData
from service.chatbot.chatbot_service import ChatBotService

router = APIRouter()


@router.post('/call/chatbot/{document_id}', response_model=ChatbotResponse)
async def call_chatbot(
        request: ChatbotCallRequest,
        document_id: str,  # 경로 변수 추가
        user: User = Depends(get_current_user),
        chatbot_service: ChatBotService = Depends(get_chatbot_service),
        session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)")
):
    """
    모든 챗봇 요청(첫 질문, 주제 선택, 부정문 선택 등)을 처리하는 통합 엔드포인트
    """
    try:
        # 서비스 레이어의 통합 메서드 호출
        return await chatbot_service.request_llm(
            action=request.action,
            user_id=user.user_id,
            session_id=session_id,
            query=request.query,
            document_html=request.document,
            delta_document=request.delta_document,
            topic_id=request.topic_id,
            negative_id=request.negative_id
        )
    except Exception as e:
        return _handle_exception(e)


@router.get("/call/chatbot/{document_id}")
async def get_chatbot_response_list(
    document_id: str,
    session_id: str = Query(..., description="조회할 대화 세션 ID"),
    user: User = Depends(get_current_user),
    chatbot_service: ChatBotService = Depends(get_chatbot_service)
):
    return await chatbot_service.get_response_list(
        user_id=user.user_id,
        document_id=document_id,
        session_id=session_id
    )


def _handle_exception(e: Exception):
    """엔드포인트 공통 예외 처리 함수"""
    err_msg = str(e).strip() or "요청 처리 중 오류가 발생했습니다."
    print(f"[chatbot/api] 예외 발생: {type(e).__name__}: {e}\n{traceback.format_exc()}")

    # 정해진 ChatbotResponse 규격에 맞춰 에러 반환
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
            "title": "Error",
        },
    )