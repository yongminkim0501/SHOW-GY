from fastapi import APIRouter, Depends, status
from service.chatbot.chatbot_service import request_llm, resume_llm_five_topic
from schemas.chatbot_schema import ChatbotRequest, ChatbotResponse, SelectionRequest, RetryRequest

router = APIRouter(tags=["챗봇"])

@router.post("/chatbot/request", response_model=ChatbotResponse, status_code=status.HTTP_200_OK)
async def request_chatbot(request: ChatbotRequest):
    return await request_llm(query=request.query, document=request.document)

@router.post("/chatbot/selection_five_topic", response_model=ChatbotResponse, status_code=status.HTTP_200_OK)
async def selection_five_topic(request: SelectionRequest):
    return await resume_llm_five_topic(topic_id=request.topic_id, query=None, type=True)

@router.post("/chatbot/selection_retry_not_topic", response_model=ChatbotResponse, status_code=status.HTTP_200_OK)
async def selection_retry_not_topic(request: RetryRequest):
    return await resume_llm_five_topic(topic_id=0, query=request.query, type=False)