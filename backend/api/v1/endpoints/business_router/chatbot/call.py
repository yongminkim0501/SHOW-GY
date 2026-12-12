import logging
import traceback
from pathlib import Path

from fastapi import APIRouter, Depends, Query, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from api.v1.depends import get_chatbot_service, get_current_user, get_document_service, get_ban_repo
from models import User
from schemas import ChatbotCallRequest, FollowUpCallRequest
from schemas.chatbot_schema import ChatbotExceptionData, EditorSelectionRequest
from service.chatbot.chatbot_service import ChatBotService
from service.document.document_service import DocumentService
from service.document.repo.ban_repo import BanRepository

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
    """프론트 통합 엔드포인트. action 분기 + 스타일/금칙어 자동 주입은 service 가 담당."""
    ctx = await chatbot_service.hydrate_request_context(
        ban_repo=ban_repo,
        document_id=document_id,
        style_profile=request.style_profile,
        ban_word_list=request.ban_word_list,
        ban_context=request.ban_context,
        team_rule=request.team_rule,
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
            input_docs=request.input_docs,
            input_docs_kind=request.input_docs_kind,
            **ctx,  # style_profile / ban_word_list / ban_context / team_rule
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

# ---------------------------------------------------------------------------
# 스트림 엔드포인트 — Server-Sent Events 로 토큰 단위 응답
# 프론트가 호출하는 경로: POST /api/v1/chatbot/call/chatbot-stream/{document_id}
# ---------------------------------------------------------------------------
@router.post("/call/chatbot-stream/{document_id}")
async def call_chatbot_stream(
    document_id: str,
    request: ChatbotCallRequest,
    chatbot_service: ChatBotService = Depends(get_chatbot_service),
    ban_repo: BanRepository = Depends(get_ban_repo),
    current_user: User = Depends(get_current_user),
    session_id: str | None = Query(None, description="기존 대화 세션 ID (없으면 새로 생성)"),
):
    """동일 입력 스키마. AI 의 SSE 토큰 스트림을 그대로 frontend 로 forward."""
    ctx = await chatbot_service.hydrate_request_context(
        ban_repo=ban_repo,
        document_id=document_id,
        style_profile=request.style_profile,
        ban_word_list=request.ban_word_list,
        ban_context=request.ban_context,
        team_rule=request.team_rule,
    )

    async def event_generator():
        # Cloudflare proxy 가 SSE 응답을 buffering 하는 문제 우회 — 시작 시점에
        # 2KB padding 한 번 + 매 yield 사이에 keepalive 코멘트를 끼워 flush 강제.
        # SSE 스펙상 ":" 로 시작하는 라인은 클라이언트가 무시하는 코멘트 라인.
        yield ":" + (" " * 2048) + "\n\n"
        try:
            async for chunk in chatbot_service.process_chatbot_call_stream(
                action=request.action,
                user_id=current_user.user_id,
                document_id=document_id,
                session_id=session_id,
                query=request.query or "",
                document_html=request.document or "",
                delta_document=request.delta_document,
                json_document=request.json_document,
                topic_id=request.topic_id,
                negative_id=request.negative_id,
                input_docs=request.input_docs,
                input_docs_kind=request.input_docs_kind,
                **ctx,
            ):
                yield chunk
        except Exception as e:
            import json as _json
            logger.error(f"[chatbot/call/chatbot-stream] 예외: {type(e).__name__}: {e}\n{traceback.format_exc()}")
            yield f"data: {_json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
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


@router.post("/extract-attachment")
async def extract_chat_attachment(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """챗봇 입력창 첨부 파일 → 텍스트 추출.

    PDF: PyMuPDF, TXT/MD: 직독. 응답: { text, filename, char_count }
    이 텍스트를 다음 챗봇 메시지의 input_docs 필드로 전송하면 AI 가 참고 문서로 활용.
    """
    filename = file.filename or "attachment"
    ext = Path(filename).suffix.lower()
    allowed = {".pdf", ".txt", ".md"}
    if ext not in allowed:
        raise HTTPException(status_code=400, detail=f"지원되지 않는 파일 형식: {ext}")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="빈 파일입니다.")
    max_bytes = 20 * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(status_code=400, detail="파일이 너무 큽니다 (20MB 제한).")

    text = ""
    try:
        if ext == ".pdf":
            import fitz  # PyMuPDF
            import io
            doc = fitz.open(stream=raw, filetype="pdf")
            pages: list[str] = []
            try:
                for page in doc:
                    t = (page.get_text("text") or "").strip()
                    if t:
                        pages.append(t)
            finally:
                doc.close()
            text = "\n\n".join(pages)
        else:
            text = raw.decode("utf-8", errors="ignore")
    except Exception as e:
        logger.error(f"[chatbot/extract-attachment] 추출 실패 {filename}: {e}")
        raise HTTPException(status_code=500, detail=f"텍스트 추출 실패: {e}")

    # 안전망: 너무 긴 텍스트는 잘라서 보냄
    MAX_CHARS = 30_000
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "\n\n[... 이하 생략 ...]"

    return {
        "status": "success",
        "data": {
            "filename": filename,
            "text": text,
            "char_count": len(text),
        },
    }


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