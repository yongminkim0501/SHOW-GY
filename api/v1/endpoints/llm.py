from typing import Any

from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, status

from api.v1.depends import get_db_session, get_redis_client

from chatbot.sevice import chatbot_request

from schemas.schema import LLMResponse, ChatRequest

router = APIRouter(tags=["챗봇"])


@router.post("/chatbot/request", response_model=LLMResponse, status_code=status.HTTP_202_ACCEPTED)
async def llm_request(
    request: ChatRequest,
    redis_client: Any = Depends(get_redis_client),
    db: Session = Depends(get_db_session),
):
    print(f"[chatbot] 요청 진입: action={request.action} thread_id={request.thread_id}")
    result = await chatbot_request(request=request, redis_client=redis_client, db=db)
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