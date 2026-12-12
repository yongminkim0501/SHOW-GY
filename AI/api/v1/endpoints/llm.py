import asyncio
import json
import logging
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from api.v1.depends import get_db_session, get_redis_client

from chatbot.sevice import chatbot_request, chatbot_request_stream, chatbot_editor_request, resolve_request_mode

from schemas.schema import LLMResponse, ChatRequest

logger = logging.getLogger(__name__)

router = APIRouter(tags=["챗봇"])


@router.post("/chatbot/request", response_model=LLMResponse, status_code=status.HTTP_202_ACCEPTED)
async def llm_request(
    request: ChatRequest,
    redis_client: Any = Depends(get_redis_client),
    db: Session = Depends(get_db_session),
):
    request_mode = resolve_request_mode(request)

    print(
        f"[chatbot] 요청 진입: mode={request_mode} action={request.action or ''} "
        f"thread_id={request.thread_id or ''}"
    )
    if request_mode == "editor":
        result = await chatbot_editor_request(request=request)
        print(f"[chatbot] editor 응답 완료: operation={result.get('operation')}")
        return result

    result = await chatbot_request(request=request, redis_client=redis_client, db=db)

    if not isinstance(result, LLMResponse):
        return result

    rt = result.response_type or ""
    data = result.data
    print(f"[chatbot] result.data type={type(data).__name__}, is_dict={isinstance(data, dict)}, has final_response={isinstance(data, dict) and 'final_response' in data}")
    if isinstance(data, dict) and "final_response" in data:
        print(f"[chatbot] data['final_response'] type={type(data['final_response']).__name__}, has negative_sentence_list={isinstance(data.get('final_response'), dict) and 'negative_sentence_list' in data.get('final_response', {})}")
    final_len = 0
    if isinstance(data, dict) and "final_response" in data:
        fr = data["final_response"]
        if isinstance(fr, list):
            final_len = len(fr)
        elif isinstance(fr, dict) and "negative_sentence_list" in fr:
            final_len = len(fr.get("negative_sentence_list") or [])
        elif isinstance(fr, dict):
            final_len = len(fr)
        elif fr:
            final_len = 1
    print(f"[chatbot] 응답 완료: response_type={rt} final_response_len={final_len}")
    return result


@router.post("/chatbot/editor/request", response_model=Any, status_code=status.HTTP_202_ACCEPTED)
async def llm_editor_request(
    request: ChatRequest,
):
    request.mode = "editor"

    if resolve_request_mode(request) != "editor":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="editor 요청은 doc.delta, user_request, cursor가 필요합니다.",
        )

    print(f"[chatbot] editor 요청 진입: schema_version={request.schema_version or ''}")
    result = await chatbot_editor_request(request=request)
    print(f"[chatbot] editor 응답 완료: operation={result.get('operation')}")
    return result


@router.post("/chatbot/request/astream", status_code=status.HTTP_200_OK)
async def llm_request(
        request: ChatRequest,
        redis_client: Any = Depends(get_redis_client),
        db: Session = Depends(get_db_session)
):
    if resolve_request_mode(request) == "editor":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="editor 요청은 스트리밍을 지원하지 않습니다. 일반 /api/v1/chatbot/request를 사용해주세요.",
        )

    """
    :return: 현재의 구조는 챗봇 창에 나오는 글자만, astream의 형식으로 출력됨
    하지만, 추가적으로 라디오 버튼, 문서 수정 (html파일), 선택 항목 등은 통으로 출력되어야 함.
    이 부분 type으로 나눠서 출력 해야함 -> 차라리 직렬화를 시켜서 넘기는 게 나을 수도?
    """
    async def stream_generator():
        try:
            async for event in chatbot_request_stream(request=request, redis_client=redis_client, db=db):
                # default=str — pydantic / LangChain 객체 같이 직렬화 불가한 값은 repr 으로 fallback (final 누락 방지)
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
        except Exception as e:
            logger.error(f"[stream] generator 예외: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        stream_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # nginx/proxy 버퍼링 차단
            "Connection": "keep-alive",
        },
    )


# ── Evaluator: Document Profile ──

class BuildProfileRequest(BaseModel):
    text: str

@router.post("/evaluator/build-profile", status_code=status.HTTP_200_OK)
async def build_profile_endpoint(request: BuildProfileRequest):
    """문서 텍스트에서 스타일 프로파일을 생성합니다."""
    if not request.text or not request.text.strip():
        raise HTTPException(status_code=400, detail="text가 비어있습니다.")

    from evaluator.extractors import build_profile

    try:
        profile = await asyncio.to_thread(build_profile, request.text)
        return {"status": "success", "data": profile}
    except Exception as e:
        logger.error(f"[evaluator] build_profile 실패: {e}")
        raise HTTPException(status_code=500, detail=f"프로파일 생성 실패: {str(e)}")


# ── Math OCR (수식 이미지 → LaTeX) ──

class OcrMathRequest(BaseModel):
    image_base64: str  # data URL prefix 없이 순수 base64 또는 data:image/png;base64,... 형태 모두 허용

# pix2tex 모델은 lazy 로딩 (첫 호출 시 ~1초 소요, 이후 캐시됨)
_latex_ocr_model = None
_latex_ocr_lock = None

def _get_latex_ocr():
    global _latex_ocr_model, _latex_ocr_lock
    if _latex_ocr_model is None:
        import threading
        if _latex_ocr_lock is None:
            _latex_ocr_lock = threading.Lock()
        with _latex_ocr_lock:
            if _latex_ocr_model is None:
                from pix2tex.cli import LatexOCR
                _latex_ocr_model = LatexOCR()
                logger.info("[evaluator] LatexOCR 모델 로드 완료")
    return _latex_ocr_model


def _ocr_math_sync(image_b64: str) -> str:
    import base64
    import io
    from PIL import Image

    # data URL prefix 제거
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]

    img_bytes = base64.b64decode(image_b64)
    img = Image.open(io.BytesIO(img_bytes))
    if img.mode != "RGB":
        img = img.convert("RGB")

    model = _get_latex_ocr()
    latex = model(img)
    return latex


@router.post("/evaluator/ocr-math", status_code=status.HTTP_200_OK)
async def ocr_math_endpoint(request: OcrMathRequest):
    """수식 이미지(base64)를 LaTeX 문자열로 변환."""
    if not request.image_base64:
        raise HTTPException(status_code=400, detail="image_base64가 비어있습니다.")

    try:
        latex = await asyncio.to_thread(_ocr_math_sync, request.image_base64)
        return {"status": "success", "data": {"latex": latex or ""}}
    except Exception as e:
        logger.error(f"[evaluator] ocr_math 실패: {e}")
        raise HTTPException(status_code=500, detail=f"수식 OCR 실패: {str(e)}")
