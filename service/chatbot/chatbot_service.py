import httpx

from core.config import settings
from schemas.chatbot_schema import ChatbotResponse

async def request_llm(query: str, document: str) -> ChatbotResponse:
    target_url = "/api/v1/chatbot/request"
    chatbot_url = settings.SERVER_URL + target_url

    async with httpx.AsyncClient() as client:
        response = await client.post(
            chatbot_url,
            json={"query": query, "document": document}
        )
        return ChatbotResponse(
            response=response
        )

async def resume_llm_five_topic(topic_id: int, query: str | None, type: bool):
    target_url = "/api/v1/chatbot/selection_five_topic"
    chatbot_url = settings.SERVER_URL + target_url
    
    if type:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                chatbot_url,
                json={
                    "topic_id": topic_id
                }
            )
            return ChatbotResponse(
                response=response
            )
    else:
        target_url = "/api/v1/chatbot/selection_retry_not_topic"
        chatbot_url = settings.SERVER_URL + target_url
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                chatbot_url,
                json={
                    "query": query
                }
            )
            return ChatbotResponse(
                response=response
            )