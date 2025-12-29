from fastapi import APIRouter, status, Depends

from api.v1.depends import get_current_user
from schemas.chatbot_schema import (
    ChatbotResponse, ChatbotRequest, ChatbotMainTopicSelectionResponse, ChatbotMainTopicIDRequest
)
from models import User
from service.chatbot.chatbot_service import request_llm, request_llm_five_topic

router = APIRouter(tags=["챗봇"])

@router.post("/chatbot", response_model=ChatbotResponse, status_code=status.HTTP_200_OK)
async def get_main_topic_by_llm(chatbot_request : ChatbotRequest, current_user: User = Depends(get_current_user)):
    return request_llm(query=chatbot_request.query, document=chatbot_request.document)

@router.post("/chatbot/selection_main_topic", response_model=ChatbotMainTopicSelectionResponse, status_code=status.HTTP_200_OK):
async def selection_main_topic_id(chatbot_request: ChatbotMainTopicIDRequest, current_user:User = Depends(get_current_user)):
    return request_llm_five_topic(topic_id = chatbot_request.topic_id, query = chatbot_request.query ,type=chatbot_request.type)