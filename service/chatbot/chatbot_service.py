import httpx

from core.config import settings
from schemas.chatbot_schema import ChatbotResponse

async def request_llm(query: str, document:str, user_id:str)->ChatbotResponse:
    target_url = "/api/v1/chatbot/request"
    chatbot_url = settings.SERVER_URL + target_url

    async with httpx.AsyncClient() as client:
        response = await client.post(
            chatbot_url,
            json={"query": query, "document": document, "user_id":user_id}
        )
        return ChatbotResponse(
            response = response
        )