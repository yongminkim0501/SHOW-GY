import json
import uuid
from typing import Any, Dict

import httpx
from fastapi.responses import StreamingResponse

from core.config import settings
from schemas.chatbot_schema import (
    ChatbotExceptionData,
    ChatbotFinalEditData,
    ChatbotMainTopicData,
    ChatbotNegativeSelectionData,
    ChatbotResponse,
    FirstChatbotData,
    FirstChatbotRequest,
    NegativeData,
    SelectMainTopicData,
    SelectMainTopicRequest,
    SelectionNegativeRequest,
    to_chatbot_payload,
)

def _get(data: Any, key: str, default: Any = None) -> Any:
    """data가 dict이거나 객체일 때 안전하게 필드 추출."""
    if data is None:
        return default
    if isinstance(data, dict):
        return data.get(key, default)
    return getattr(data, key, default)

def _ensure_serializable(value: Any) -> Any:
    """JSON 직렬화 가능하도록 변환."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_ensure_serializable(v) for v in value]
    if isinstance(value, dict):
        return {k: _ensure_serializable(v) for k, v in value.items()}
    return str(value)


async def llm_response_serialization(response_type: str, data: Any) -> Dict[str, Any]:
    """response_type에 맞춰 Pydantic 모델을 사용하여 직렬화."""
    fr = _get(data, "final_response")

    if response_type == "selection_main_topic":
        return ChatbotMainTopicData(
            final_response=_ensure_serializable(fr) if fr else []
        ).model_dump()

    if response_type in ("selection_negative_sentence", "negative_selection"):
        if not isinstance(fr, dict):
            return ChatbotNegativeSelectionData().model_dump()

        n_id = fr.get("negative_id_list") or fr.get("negative_id") or []
        return ChatbotNegativeSelectionData(
            final_response=_ensure_serializable(fr),
            negative_id_list=_ensure_serializable(n_id),
            negative_id=_ensure_serializable(n_id),
            negative_sentence_list=_ensure_serializable(fr.get("negative_sentence_list") or []),
            negative_sentence_reason=_ensure_serializable(fr.get("negative_sentence_reason") or []),
            highlighted_html=_ensure_serializable(fr.get("highlighted_html") or "")
        ).model_dump()

    if response_type == "final_edit":
        html = fr if isinstance(fr, str) else (str(fr) if fr is not None else "")
        return ChatbotFinalEditData(final_response=html).model_dump()

    # Exception 처리
    err_msg = fr
    if err_msg is None:
        err_msg = _get(data, "err_msg") or _get(data, "exception_final_response") or "예외가 발생했습니다."

    return ChatbotExceptionData(
        final_response=_ensure_serializable(err_msg),
        exception_final_response=_ensure_serializable(err_msg)
    ).model_dump()

class ChatBotService:
    def __init__(self, repo, document_service, redis_client):
        self.repo = repo
        self.document_service = document_service
        self.redis_client = redis_client

    async def get_response_list(self, user_id, document_id):
        chatbot_key = f"dialog:{user_id}:{document_id}"
        response_data : list = await self.redis_client.get_redis_data(key = chatbot_key)
        return response_data

    async def save_dialogue_data(self, key, content):
        await self.redis_client.right_push(key = key, data = content)

    async def astream_request_llm(self, session_id: str | None, query: str, document_html: str, user_id: str):
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request/astream"
        json_document = await self.document_service.parse_to_json_list(document_html)
        document_id = "temp_doc"
        document_session_id = session_id or str(uuid.uuid4())
        thread_id = f"u:{user_id}|d:{document_id}|s:{document_session_id}"

        if not await self.repo.check_session_exists(session_id=thread_id):
            await self.repo.generate_chat_session(
                session_id=thread_id,
                user_id=user_id,
                document_id=document_id,
                title="새로운 대화"
            )

        req = FirstChatbotRequest(
            thread_id=thread_id,
            action="first",
            data=FirstChatbotData(
                query=query,
                document=document_html,
                json_document=json_document,
            ),
        )
        payload = to_chatbot_payload(req)

        async def stream_generator():
            accumulated_data = []
            generated_title = ""
            # 클라이언트가 후속 요청에 사용할 수 있도록 session_id, thread_id를 첫 이벤트로 전달
            yield f"data: {json.dumps({'type': 'session', 'session_id': document_session_id, 'thread_id': thread_id}, ensure_ascii=False)}\n\n"
            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    async with client.stream("POST", target_url, json=payload) as response:
                        response.raise_for_status()
                        async for line in response.aiter_lines():
                            if not line:
                                continue
                            yield f"{line}\n\n"
                            if line.startswith("data: "):
                                try:
                                    json_str = line[6:].strip()
                                    data_json = json.loads(json_str)
                                    if data_json.get("type") == "metadata":
                                        generated_title = data_json.get("ai_generated_title") or generated_title
                                    accumulated_data.append(json_str)
                                except json.JSONDecodeError:
                                    continue
            except Exception as e:
                err_msg = str(e)
                yield f"data: {json.dumps({'type': 'error', 'status': 'error', 'message': err_msg}, ensure_ascii=False)}\n\n"
            finally:
                if accumulated_data:
                    await self.repo.save_ai_chat_db(session_id=thread_id, data="\n".join(accumulated_data), role=False)
                if generated_title:
                    await self.repo.update_chat_session_for_title(session_id=thread_id, title=generated_title)

        return StreamingResponse(stream_generator(), media_type="text/event-stream")

    async def request_llm(
        self,
        query: str,
        document_html: str,
        user_id: str,
        session_id: str | None = None,
    ) -> ChatbotResponse:
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request"
        json_document = await self.document_service.parse_to_json_list(document_html)
        document_id = "temp_doc"
        doc_session_id = session_id or user_id
        thread_id = f"u:{user_id}|d:{document_id}|s:{doc_session_id}"

        req = FirstChatbotRequest(
            thread_id=thread_id,
            action="first",
            data=FirstChatbotData(
                query=query,
                document=document_html,
                json_document=json_document,
            ),
        )
        payload = to_chatbot_payload(req)

        async with httpx.AsyncClient() as client:
            response = await client.post(target_url, json=payload)
            response.raise_for_status()
            result_data = response.json()
            response_type = result_data.get("response_type", "")
            serialized_data = await llm_response_serialization(
                response_type=response_type,
                data=result_data.get("data"),
            )
            return ChatbotResponse(
                status=result_data.get("status", "success"),
                response_type=response_type,
                data=serialized_data,
                message=result_data.get("message"),
                title=result_data.get("title", ""),
            )

    async def request_llm_follow_up(
        self,
        session_id: str,
        action: str,
        user_id: str,
        topic_id: str | None = None,
        negative_id: str | None = None,
    ) -> ChatbotResponse:
        """후속 액션(주제 선택, 부정문 선택)을 같은 thread_id로 AI에 전달."""
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request"
        document_id = "temp_doc"
        thread_id = f"u:{user_id}|d:{document_id}|s:{session_id}"

        if action == "selection_main_topic":
            if not topic_id:
                raise ValueError("selection_main_topic 시 topic_id는 필수입니다.")
            req = SelectMainTopicRequest(thread_id=thread_id, data=SelectMainTopicData(topic_id=topic_id))
        elif action == "selection_negative_topic":
            if not negative_id:
                raise ValueError("selection_negative_topic 시 negative_id는 필수입니다.")
            req = SelectionNegativeRequest(thread_id=thread_id, data=NegativeData(negative_id=negative_id))
        else:
            raise ValueError(f"지원하지 않는 후속 액션: {action}")

        payload = to_chatbot_payload(req)

        async with httpx.AsyncClient() as client:
            response = await client.post(target_url, json=payload)
            # AI가 4xx/5xx 또는 HTML 등 비정상 응답 시 500 방지
            if response.status_code >= 400:
                err_msg = "AI 서버 오류"
                try:
                    body = response.json()
                    err_msg = body.get("message") or err_msg
                    d = body.get("data")
                    if isinstance(d, dict):
                        err_msg = d.get("final_response") or err_msg
                except Exception:
                    pass
                return ChatbotResponse(
                    status="error",
                    response_type="exception",
                    data=ChatbotExceptionData(
                        final_response=err_msg,
                        exception_final_response=err_msg,
                    ).model_dump(),
                    message=err_msg,
                    title="",
                )
            try:
                result_data = response.json()
            except Exception as e:
                return ChatbotResponse(
                    status="error",
                    response_type="exception",
                    data=ChatbotExceptionData(
                        final_response="AI 응답 형식 오류",
                        exception_final_response="AI 응답 형식 오류",
                    ).model_dump(),
                    message=f"AI 응답 형식 오류: {e!s}",
                    title="",
                )
            response_type = result_data.get("response_type", "") or ""
            data_raw = result_data.get("data")
            if not isinstance(data_raw, dict):
                data_raw = {}
            serialized_data = await llm_response_serialization(
                response_type=response_type,
                data=data_raw,
            )
            if not isinstance(serialized_data, dict):
                serialized_data = ChatbotExceptionData(
                    final_response="직렬화 오류",
                    exception_final_response="직렬화 오류",
                ).model_dump()
            # ChatbotResponse: title은 str만 허용, message는 Optional[str]
            title_val = result_data.get("title")
            title_str = title_val if isinstance(title_val, str) else ""
            msg_val = result_data.get("message")
            message_str = msg_val if (msg_val is None or isinstance(msg_val, str)) else str(msg_val)
            return ChatbotResponse(
                status=result_data.get("status", "success") or "success",
                response_type=response_type,
                data=serialized_data,
                message=message_str,
                title=title_str,
            )