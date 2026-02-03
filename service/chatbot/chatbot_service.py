import httpx
import uuid

from fastapi.responses import StreamingResponse

from core.config import settings
from schemas.chatbot_schema import ChatbotResponse
from service.chatbot.chatbot_db import ChatbotRepository
from service.document.document_service import DocumentService

# 이 코드가 작동한다는 의미 -> 챗봇 응답이 Response type을 나누지 않고 통으로 data로 받는다는 가정 하에 작성
async def llm_response_serialization(response_type:str, data): # -> 여기에 직렬화 코드 추가 해야 함
    if response_type == "selection_main_topic":
        final_response = {}
    elif response_type == "negative_selection":
        final_response = {}
    elif response_type == "edit":
        final_response = {}
    else:
        final_response = {}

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
        response_type = result_data["response_type"]
        result_data = await llm_response_serialization(response_type=response_type, data = result_data)

        return ChatbotResponse(**result_data)

async def astream_request_llm(query: str, document_service: DocumentService, document_html : str, user_id:str):
    target_url = "/api/v1/chatbot/request"
    chatbot_url = settings.SERVER_URL + target_url
    json_document = document_service.parse_to_json_list(document_html)
    document_id = "임시"
    document_session_id = str(uuid.uuid4())
    payload = {
        "thread_id": f"u:{user_id}|d:{document_id}|s:{document_session_id}",
        "action": "first",
        "json_document": json_document,
        "query": query,
        "document": document_html,
    }

    async def stream_generator():
        save_data = ""
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("POST", chatbot_url, json=payload) as response: #-> POST를 통하여 stream 시작
                    async for line in response.aiter_lines(): # -> Chatbot 서버에서 보낸 SSE 한 줄씩 읽음
                        if line:
                            # 받은 데이터를 그대로 프론트엔드에 yield
                            yield f"{line}\n\n"
                            save_data += line + "\n"
        finally:
            if save_data:
                await save_ai_chat_db(document_session_id, save_data)

    return StreamingResponse(stream_generator(), media_type="text/event-stream")

class ChatBotService:
    def __init__(self, repo : ChatbotRepository, document_service : DocumentService):
        self.repo = repo
        self.document_service = document_service

    async def astream_request_llm(self, query: str, document_html : str, user_id:str):
        target_url = "/api/v1/chatbot/request"
        chatbot_url = settings.SERVER_URL + target_url
        json_document = self.document_service.parse_to_json_list(document_html)
        document_id = "임시"
        document_session_id = str(uuid.uuid4())
        payload = {
            "thread_id": f"u:{user_id}|d:{document_id}|s:{document_session_id}",
            "action": "first",
            "json_document": json_document,
            "query": query,
            "document": document_html,
        }

        async def stream_generator():
            save_data = ""
            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    async with client.stream("POST", chatbot_url, json=payload) as response: #-> POST를 통하여 stream 시작
                        async for line in response.aiter_lines(): # -> Chatbot 서버에서 보낸 SSE 한 줄씩 읽음
                            if line:
                                # 받은 데이터를 그대로 프론트엔드에 yield
                                yield f"{line}\n\n"
                                save_data += line + "\n"
            finally:
                if save_data:
                    await self.repo.save_ai_chat_db(session_id = document_session_id, data = save_data)