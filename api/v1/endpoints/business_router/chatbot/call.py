import traceback

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from api.v1.depends import get_chatbot_service, get_current_user
from models import User
from schemas import ChatbotCallRequest, FollowUpCallRequest
from schemas.chatbot_schema import ChatbotExceptionData, EditorSelectionRequest
from service.chatbot.chatbot_service import ChatBotService

router = APIRouter()


# ---------------------------------------------------------------------------
# 프론트엔드 통합 엔드포인트 — 모든 action을 하나의 경로로 처리
# 프론트가 호출하는 경로: POST /api/v1/chatbot/call/chatbot/{document_id}
# ---------------------------------------------------------------------------
@router.post("/call/chatbot/{document_id}")
async def call_chatbot_unified(
    document_id: str,
    request: ChatbotCallRequest,
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
    session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)"),
):
    """프론트 통합 엔드포인트. action에 따라 분기 처리."""
    try:
        if request.action == "first":
            return await chatbot_service.request_llm(
                query=request.query or "",
                document_html=request.document or "",
                user_id=current_user.user_id,
                session_id=session_id,
                delta_document=request.delta_document,
            )
        else:
            # 후속 액션: selection_main_topic, selection_negative_topic
            if not session_id:
                raise ValueError("후속 요청 시 session_id는 필수입니다.")
            return await chatbot_service.request_llm_follow_up(
                session_id=session_id,
                action=request.action,
                user_id=current_user.user_id,
                topic_id=request.topic_id,
                negative_id=request.negative_id,
            )
    except Exception as e:
        err_msg = str(e).strip() or "요청 처리 중 오류가 발생했습니다."
        print(f"[chatbot/call/chatbot] 예외: {type(e).__name__}: {e}\n{traceback.format_exc()}")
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

'''
# ---------------------------------------------------------------------------
# 레거시 엔드포인트 (기존 호환용)
# ---------------------------------------------------------------------------
@router.post("/call/astream")
async def call_llm_astream(
    request: ChatbotCallRequest,
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
    session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)"),
):
    return await chatbot_service.astream_request_llm(
        session_id=session_id,
        query=request.query or "",
        document_html=request.document or "",
        user_id=current_user.user_id,
        delta_document=request.delta_document,
    )

'''
@router.post("/editor")
async def call_editor_selection(
    request: EditorSelectionRequest,
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
):
    """드래그 선택 영역 편집 — AI editor 엔드포인트에 프록시."""
    try:
        return await chatbot_service.request_editor_selection(
            request=request,
            user_id=current_user.user_id,
        )
    except Exception as e:
        return JSONResponse(
            status_code=200,
            content={
                "operation": "error",
                "edits": [],
                "explain": str(e) or "편집 요청 처리 중 오류가 발생했습니다.",
            },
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