import json
from typing import Any

from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from api.v1.depends import get_db_session, get_redis_client

from chatbot.sevice import chatbot_request, chatbot_editor_request

from schemas.schema import LLMResponse, ChatRequest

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

    print(
        f"[chatbot] legacy 요청 진입: action={request.action or ''} "
        f"thread_id={request.thread_id or ''}"
    )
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
    if request.schema_version not in {"1.0", "1.1"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="editor 요청은 schema_version(1.0 또는 1.1)이 필요합니다.",
        )

    print(f"[chatbot] editor 요청 진입: schema_version={request.schema_version}")
    result = await chatbot_editor_request(request=request)
    print(f"[chatbot] editor 응답 완료: operation={result.get('operation')}")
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
