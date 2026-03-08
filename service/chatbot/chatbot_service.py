import json
import uuid
import httpx
import datetime
from typing import Any, Dict, Optional
from core.config import settings
from schemas import (
    ChatbotCallRequest,
    ChatbotResponse,
    ChatbotExceptionData,
    ChatbotMainTopicData,
    ChatbotNegativeSelectionData,
    ChatbotFinalEditData,
    QuillDelta,
)

class ChatBotService:
    def __init__(self, repo, document_service, redis_client):
        self.repo = repo
        self.document_service = document_service
        self.redis_client = redis_client

    @staticmethod
    async def serialize_llm_data(response_type: str, data: Any) -> Dict[str, Any]:
        """AI 서버의 응답 데이터를 서비스 규격에 맞게 직렬화"""
        if not data:
            return ChatbotExceptionData(final_response="데이터가 없습니다.").model_dump()

        fr = data.get("final_response") if isinstance(data, dict) else data

        if response_type == "selection_main_topic":
            return ChatbotMainTopicData(final_response=fr if isinstance(fr, list) else []).model_dump()

        if response_type in ("selection_negative_sentence", "negative_selection", "selection_negative_topic"):
            if not isinstance(fr, dict): return ChatbotNegativeSelectionData().model_dump()
            n_id = fr.get("negative_id_list") or fr.get("negative_id") or []
            return ChatbotNegativeSelectionData(
                final_response=fr,
                negative_id_list=n_id if isinstance(n_id, list) else [n_id],
                negative_id=n_id if isinstance(n_id, list) else [n_id],
                negative_sentence_list=fr.get("negative_sentence_list") or [],
                negative_sentence_reason=fr.get("negative_sentence_reason") or [],
                highlighted_html=fr.get("highlighted_html") or "",
                highlighted_delta=fr.get("highlighted_delta")  # Quill Delta(ops) — 문서 소통용
            ).model_dump()

        if response_type in ("final_edit", "edit_document"):
            # final_response: Quill Delta {"ops": [...]} 또는 하위호환 str
            if isinstance(fr, dict) and "ops" in fr:
                payload = fr
            elif isinstance(fr, str):
                payload = fr
            else:
                payload = {"ops": []} if isinstance(fr, dict) else (str(fr) if fr else "")
            return ChatbotFinalEditData(final_response=payload).model_dump()

        return ChatbotExceptionData(final_response=str(fr), exception_final_response=str(fr)).model_dump()

    async def request_llm(
            self,
            action: str,
            user_id: str,
            session_id: Optional[str] = None,
            query: Optional[str] = None,
            document_html: Optional[str] = None,
            delta_document: Optional[QuillDelta] = None,
            topic_id: Optional[str] = None,
            negative_id: Optional[str] = None
    ) -> ChatbotResponse:
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request"

        # 1. 식별자 및 Redis 키 설정
        document_id = "temp_doc"
        document_session_id = session_id or str(uuid.uuid4())
        thread_id = f"u:{user_id}|d:{document_id}|s:{document_session_id}"
        chatbot_redis_key = f"dialog:{user_id}:{document_id}:{document_session_id}"

        # 2. [Redis 저장] 유저 질문/액션 기록
        # Delta가 있으면 Delta를, 없으면 일반 텍스트 쿼리를 저장
        user_content = delta_document.model_dump() if delta_document else (query or f"Action: {action}")
        user_message = {
            "role": "user",
            "content": user_content,
            "action": action,
            "timestamp": datetime.datetime.now().isoformat()
        }
        await self.redis_client.right_push(key=chatbot_redis_key, data=user_message)

        # 3. AI 서버 통신
        try:
            req = ChatbotCallRequest(
                action=action, thread_id=thread_id, query=query,
                document=document_html, delta_document=delta_document,
                topic_id=topic_id, negative_id=negative_id
            )

            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(target_url, json=req.to_payload())
                response.raise_for_status()
                result = response.json()

            # 4. 데이터 직렬화
            response_type = result.get("response_type", "exception")
            serialized_data = await self.serialize_llm_data(response_type, result.get("data"))

            # 5. [Redis 저장] AI 응답 기록
            ai_message = {
                "role": "assistant",
                "response_type": response_type,
                "content": serialized_data,
                "title": result.get("title", ""),
                "timestamp": datetime.datetime.now().isoformat()
            }
            await self.redis_client.right_push(key=chatbot_redis_key, data=ai_message)

            # 6. 세션 관리 및 응답 반환
            if action == "first" and not await self.repo.check_session_exists(thread_id):
                await self.repo.generate_chat_session(
                    session_id=thread_id, user_id=user_id,
                    document_id=document_id, title=result.get("title") or "새로운 대화"
                )

            return ChatbotResponse(
                status="success", response_type=response_type, data=serialized_data,
                message=result.get("message"), title=result.get("title", "")
            )

        except Exception as e:
            return self._build_exception_response(str(e), "exception")

    async def get_response_list(self, user_id: str, document_id: str, session_id: str):
        """특정 세션의 전체 대화 내역 조회"""
        chatbot_key = f"dialog:{user_id}:{document_id}:{session_id}"
        # redis_client.get_redis_data가 리스트 전체를 반환한다고 가정
        response_data = await self.redis_client.get_redis_data(key=chatbot_key)
        return response_data if response_data else []

    def _build_exception_response(self, message: str, response_type: str) -> ChatbotResponse:
        return ChatbotResponse(
            status="error", response_type=response_type,
            data=ChatbotExceptionData(final_response=message, exception_final_response=message).model_dump(),
            message=message
        )