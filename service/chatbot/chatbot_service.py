import httpx

from core.config import settings
from schemas.chatbot_schema import ChatbotResponse
from service.document.document_service import DocumentService


async def request_llm(query: str, document_service: DocumentService, document_html:str, user_id:str)->ChatbotResponse:
    target_url = "/api/v1/chatbot/request"
    chatbot_url = settings.SERVER_URL + target_url
    json_document = document_service.parse_to_json_list(document_html)
    async with httpx.AsyncClient() as client:
        payload = {
            "thread_id": user_id,
            "action": "first",
            "json_document": json_document,
            "query": query,
            "document": document_html
        }
        response = await client.post(
            chatbot_url,
            json=payload
        )

        response.raise_for_status()
        result_data = response.json()

        return ChatbotResponse(**result_data)