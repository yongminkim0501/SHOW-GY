import logging
import traceback

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from api.v1.depends import get_chatbot_service, get_current_user, get_document_service, get_ban_repo
from models import User
from schemas import ChatbotCallRequest, FollowUpCallRequest
from schemas.chatbot_schema import ChatbotExceptionData, EditorSelectionRequest
from service.chatbot.chatbot_service import ChatBotService
from service.document.document_service import DocumentService
from service.document.ban_repo import BanRepository

logger = logging.getLogger(__name__)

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
    document_service: DocumentService = Depends(get_document_service),
    ban_repo: BanRepository = Depends(get_ban_repo),
    current_user: User = Depends(get_current_user),
    session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)"),
):
    """프론트 통합 엔드포인트. action에 따라 분기 처리."""
    # 문서의 승인자 스타일 프로필 + 금칙어/문맥 조회
    style_profile = request.style_profile
    ban_word_list = request.ban_word_list
    ban_context = request.ban_context

    if document_id.isdigit():
        try:
            approver_id = await document_service.repo.get_approver_id_by_document(int(document_id))
            if approver_id:
                if not style_profile:
                    style_profile = await document_service.get_style_profile_by_document(int(document_id))
                if ban_word_list is None:
                    ban_word_list = await ban_repo.get_ban_word_list(approver_id=approver_id)
                if ban_context is None:
                    ban_context = await ban_repo.get_ban_context(approver_id=approver_id)
        except Exception as e:
            # 스타일/금칙어 조회 실패는 챗봇 호출 자체를 막지는 않지만 추적은 필요
            logger.warning(
                f"[chatbot/call] approver 컨텍스트 조회 실패 doc_id={document_id}: "
                f"{type(e).__name__}: {e}"
            )

    try:
        return await chatbot_service.request_llm(
            action=request.action,
            query=request.query or "",
            document_html=request.document or "",
            user_id=current_user.user_id,
            document_id=document_id,
            session_id=session_id,
            delta_document=request.delta_document,
            json_document=request.json_document,
            topic_id=request.topic_id,
            negative_id=request.negative_id,
            style_profile=style_profile,
            ban_word_list=ban_word_list,
            ban_context=ban_context,
        )
    except Exception as e:
        err_msg = str(e).strip() or "요청 처리 중 오류가 발생했습니다."
        logger.error(f"[chatbot/call/chatbot] 예외: {type(e).__name__}: {e}\n{traceback.format_exc()}")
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
    """드래그 선택 편집 — AI 서버 /chatbot/editor/request 프록시."""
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
    document_id: str = Query("temp_doc", description="문서 ID"),
):
    """후속 액션: 주제 선택(selection_main_topic), 부정문 선택(selection_negative_topic). 같은 session_id로 이어짐."""
    try:
        return await chatbot_service.request_llm(
            action=request.action,
            user_id=current_user.user_id,
            document_id=document_id,
            session_id=session_id,
            topic_id=request.topic_id,
            negative_id=request.negative_id,
        )
    except Exception as e:
        err_msg = str(e).strip() or "후속 요청 처리 중 오류가 발생했습니다."
        logger.error(f"[chatbot/call] 후속 요청 예외: {type(e).__name__}: {e}\n{traceback.format_exc()}")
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


@router.get("/sessions/{document_id}")
async def get_chat_sessions(
    document_id: str,
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
):
    """특정 문서의 모든 채팅 세션 목록 반환."""
    sessions = await chatbot_service.repo.get_sessions_by_document(
        user_id=current_user.user_id,
        document_id=document_id,
    )
    return {"status": "success", "data": sessions}


@router.get("/history/{document_id}")
async def get_chat_history(
    document_id: str,
    session_id: str = Query(..., description="대화 세션 ID"),
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    current_user: User = Depends(get_current_user),
):
    """특정 세션의 전체 대화 내역 조회 (Redis)."""
    history = await chatbot_service.get_response_list(
        user_id=current_user.user_id,
        document_id=document_id,
        session_id=session_id,
    )
    return {"status": "success", "data": history}