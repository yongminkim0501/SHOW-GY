import httpx

from core.config import settings
from schemas.chatbot_schema import ChatbotResponse

async def request_llm(query: str, document:str, user_id:str)->ChatbotResponse:
    target_url = "/api/v1/chatbot/request"
    chatbot_url = settings.SERVER_URL + target_url

    async with httpx.AsyncClient() as client:
        payload = {
            "thread_id": user_id,
            "action": "first",
            "query": query,
            "document": document
        }
        response = await client.post(
            chatbot_url,
            json=payload
        )

        response.raise_for_status()
        result_data = response.json()

        return ChatbotResponse(**result_data)