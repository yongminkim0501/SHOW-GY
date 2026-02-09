import httpx
import uuid
import json
from typing import Any, Dict

from fastapi.responses import StreamingResponse

from core.config import settings
from schemas import *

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


# --- 3. Main Service Class ---

class ChatBotService:
    def __init__(self, repo, document_service):
        self.repo = repo
        self.document_service = document_service

    async def astream_request_llm(self, session_id: str | None, query: str, document_html: str, user_id: str):
        """스트리밍 요청 처리 및 DB 저장"""
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request/astream"

        # 문서 전처리 및 세션 ID 생성
        json_document = await self.document_service.parse_to_json_list(document_html)
        document_id = "temp_doc"  # 필요 시 비즈니스 로직에 따라 변경
        document_session_id = session_id or str(uuid.uuid4())
        thread_id = f"u:{user_id}|d:{document_id}|s:{document_session_id}"

        # 세션 존재 여부 확인 및 생성
        if not await self.repo.check_session_exists(session_id=thread_id):
            await self.repo.generate_chat_session(
                session_id=thread_id,
                user_id=user_id,
                document_id=document_id,
                title="새로운 대화"
            )

        payload = {
            "thread_id": thread_id,
            "action": "first",
            "json_document": json_document,
            "query": query,
            "document": document_html,
        }

        async def stream_generator():
            accumulated_data = []
            generated_title = ""

            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    async with client.stream("POST", target_url, json=payload) as response:
                        response.raise_for_status()
                        async for line in response.aiter_lines():
                            if not line:
                                continue

                            # 클라이언트에 즉시 전송
                            yield f"{line}\n\n"

                            # 데이터 저장을 위한 파싱 로직
                            if line.startswith("data: "):
                                try:
                                    json_str = line[6:].strip()
                                    data_json = json.loads(json_str)

                                    # 메타데이터에서 제목 추출
                                    if data_json.get("type") == "metadata":
                                        generated_title = data_json.get("ai_generated_title") or generated_title

                                    accumulated_data.append(json_str)
                                except json.JSONDecodeError:
                                    continue
            except Exception as e:
                error_msg = json.dumps({"status": "error", "message": str(e)})
                yield f"data: {error_msg}\n\n"
            finally:
                # 스트리밍 종료 후 DB 저장
                if accumulated_data:
                    await self.repo.save_ai_chat_db(
                        session_id=thread_id,
                        data="\n".join(accumulated_data),
                        role=False
                    )
                if generated_title:
                    await self.repo.update_chat_session_for_title(
                        session_id=thread_id,
                        title=generated_title
                    )

        return StreamingResponse(stream_generator(), media_type="text/event-stream")

    async def request_llm(self, query: str, document_html: str, user_id: str) -> ChatbotResponse:
        """단발성(Non-streaming) 요청 처리"""
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request"
        json_document = await self.document_service.parse_to_json_list(document_html)

        async with httpx.AsyncClient() as client:
            payload = {
                "thread_id": user_id,
                "action": "first",
                "json_document": json_document,
                "query": query,
                "document": document_html
            }
            response = await client.post(target_url, json=payload)
            response.raise_for_status()

            result_data = response.json()
            response_type = result_data.get("response_type", "")

            # 정해진 스키마에 따라 데이터 직렬화
            serialized_data = await llm_response_serialization(
                response_type=response_type,
                data=result_data.get("data")
            )

            return ChatbotResponse(
                status=result_data.get("status", "success"),
                response_type=response_type,
                data=serialized_data,
                message=result_data.get("message"),
                title=result_data.get("title", ""),
            )