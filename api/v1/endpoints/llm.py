from typing import Any

from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, status

from api.v1.depends import get_db, get_redis_client
from chatbot.service import llm_response, next_step_to_topic_selection, retry_main_topic_service, final_edit
from schemas.schema import LLMResponse, ChatbotStepResponse, ChatbotRetryResponse

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/chatbot/request", response_model = LLMResponse, status_code = status.HTTP_200_OK)
async def large_language_model_call(
        query: str,
        document: str,
        redis_client:Any = Depends(get_redis_client),
        db: Session = Depends(get_db)
):
    return await llm_response(query = query, data = document, redis_client = redis_client, db = db)
# 실시간 응답 형식으로 보여주기 위해서는 SSE 방식을 사용 해야 함
# 사용자가 보는 화면까지 실시간 전달되기 위해서는 모든 구간이 스트리밍 통로로 연결되어야 함
# LLM : 토큰 단위 응답 생성
# 챗봇 서버 : app.stream() 메서드를 사용하여 중간 단계(node) 정보와 토큰을 스트리밍
# 메인 서버 : 챗봇 서버가 보내주는 stream 데이터를 받아서 클라이언트(프론트엔드)로 그대로 중계 (Relay)
# 클라이언트 : 받은 데이터를 실시간 화면에 렌더링
# Langgraph 스트리밍 2가지 -> Updates 스트리밍(어떤 노드가 실행 중인지, 중간 상태가 무엇인지),
# -> Tokens 스트리밍 (실시간 타이핑 효과)

@router.post("/api/v1/chatbot/selection_five_topic", response_model = ChatbotStepResponse, status_code = status.HTTP_202_ACCEPTED)
async def main_topic_selection(
        topic_id: str | None,
        redis_client:Any = Depends(get_redis_client),
        db: Session = Depends(get_db)
):
    # 만약 5가지 주제문 중 하나를 골랐다면, -> negative 문장 출력까지 확인 완료
    return await next_step_to_topic_selection(topic_id = topic_id, redis_client = redis_client, db = db)

@router.post("/api/v1/chatbot/selection_retry_not_topic", response_model = ChatbotRetryResponse, status_code = status.HTTP_202_ACCEPTED)
async def retry_main_topic_selection(
        query: str | None,
        redis_client:Any = Depends(get_redis_client),
        db: Session = Depends(get_db)
):
    # 5가지 주제문 중 하나를 고르지 않았다면,
    return await retry_main_topic_service(query = query, redis_client = redis_client, db = db)

@router.post("/api/v1/chatbot/edit_document", response_model = LLMResponse, status_code = status.HTTP_202_ACCEPTED)
async def edit_document(
        redis_client:Any = Depends(get_redis_client),
        db: Session = Depends(get_db)
):
    # 부정문 중 추가 선택 없이, 그대로 진행한다면 -> 추후 부정문 중 맘에 들지 않는 문장을 선택했을 때도 함께 처리할 예정
    return await final_edit(redis_client = redis_client, db = db)