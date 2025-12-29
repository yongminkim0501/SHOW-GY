import httpx

from core.config import settings
from schemas.chatbot_schema import ChatbotResponse

async def request_llm(query: str, document:str)->ChatbotResponse:
    target_url = "/api/v1/chatbot/request"
    chatbot_url = settings.server_url + target_url

    async with httpx.AsyncClient() as client:
        response = await client.post(
            chatbot_url,
            json={"query": query, "document": document}
        )
        return ChatbotResponse(
            response = response
        )