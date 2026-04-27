import asyncio
import json
import logging
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from api.v1.depends import get_db_session, get_redis_client

from chatbot.sevice import chatbot_request, chatbot_editor_request

from schemas.schema import LLMResponse, ChatRequest

logger = logging.getLogger(__name__)

router = APIRouter(tags=["챗봇"])


@router.post("/chatbot/request", response_model=LLMResponse, status_code=status.HTTP_202_ACCEPTED)
async def llm_request(
    request: ChatRequest,
    redis_client: Any = Depends(get_redis_client),
    db: Session = Depends(get_db_session),
):
    if request.schema_version in {"1.0", "1.1"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="schema_version 요청은 /api/v1/chatbot/editor/request 엔드포인트를 사용해주세요.",
        )

    logger.info(
        f"[chatbot] legacy 요청 진입: action={request.action or ''} "
        f"thread_id={request.thread_id or ''}"
    )
    result = await chatbot_request(request=request, redis_client=redis_client, db=db)

    if not isinstance(result, LLMResponse):
        return result

    rt = result.response_type or ""
    data = result.data
    logger.info(f"[chatbot] result.data type={type(data).__name__}, is_dict={isinstance(data, dict)}, has final_response={isinstance(data, dict) and 'final_response' in data}")
    if isinstance(data, dict) and "final_response" in data:
        logger.info(f"[chatbot] data['final_response'] type={type(data['final_response']).__name__}, has negative_sentence_list={isinstance(data.get('final_response'), dict) and 'negative_sentence_list' in data.get('final_response', {})}")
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
    logger.info(f"[chatbot] 응답 완료: response_type={rt} final_response_len={final_len}")
    return result


@router.post("/chatbot/editor/request", response_model=Any, status_code=status.HTTP_202_ACCEPTED)
async def llm_editor_request(
    request: ChatRequest,
):
    if request.schema_version not in {"1.0", "1.1"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="editor 요청은 schema_version(1.0 또는 1.1)이 필요합니다.",
        )

    logger.info(f"[chatbot] editor 요청 진입: schema_version={request.schema_version}")
    result = await chatbot_editor_request(request=request)
    logger.info(f"[chatbot] editor 응답 완료: operation={result.get('operation')}")
    return result


@router.post("/chatbot/request/astream", status_code=status.HTTP_200_OK)
async def llm_request(
        request: ChatRequest,
        redis_client: Any = Depends(get_redis_client),
        db: Session = Depends(get_db_session)
):
    if request.schema_version in {"1.0", "1.1"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="editor 요청은 스트리밍을 지원하지 않습니다. /api/v1/chatbot/editor/request를 사용해주세요.",
        )

    """
    :return: 현재의 구조는 챗봇 창에 나오는 글자만, astream의 형식으로 출력됨
    하지만, 추가적으로 라디오 버튼, 문서 수정 (html파일), 선택 항목 등은 통으로 출력되어야 함.
    이 부분 type으로 나눠서 출력 해야함 -> 차라리 직렬화를 시켜서 넘기는 게 나을 수도?
    """
    async def stream_generator():
        # chatbot_request가 이제는 'async for'가 가능한 AsyncGenerator여야 합니다.
        async for event in chatbot_request(request=request, redis_client=redis_client, db=db):
            # event는 {'type': 'token', 'text': '안녕'} 같은 dict 형태라고 가정
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        # 마지막에 스트림 종료를 알리는 신호 (선택 사항)
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream_generator(), media_type="text/event-stream")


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
