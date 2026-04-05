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
from service.document.document_converter import html_to_delta

# 공유 httpx 클라이언트 (커넥션 풀 재사용)
_shared_http_client: Optional[httpx.AsyncClient] = None


def _get_http_client() -> httpx.AsyncClient:
    global _shared_http_client
    if _shared_http_client is None or _shared_http_client.is_closed:
        _shared_http_client = httpx.AsyncClient(
            timeout=60.0,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _shared_http_client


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

        if response_type == "negative_selection":
            if not isinstance(fr, dict): return ChatbotNegativeSelectionData().model_dump()
            n_id = fr.get("negative_id_list") or fr.get("negative_id") or []
            h_html = fr.get("highlighted_html") or ""
            h_delta = fr.get("highlighted_delta") or {}
            # highlighted_delta가 없으면 highlighted_html에서 변환
            if not h_delta and h_html:
                h_delta = html_to_delta(h_html)
            return ChatbotNegativeSelectionData(
                negative_sentence_list=fr.get("negative_sentence_list") or [],
                negative_id_list=n_id if isinstance(n_id, list) else [n_id],
                negative_sentence_reason=fr.get("negative_sentence_reason") or [],
                highlighted_delta=h_delta,
            ).model_dump()

        if response_type in ("final_edit", "edit_document"):
            # AI가 HTML 문자열로 반환하면 Quill Delta로 변환
            if isinstance(fr, dict) and "ops" in fr:
                payload = fr
            elif isinstance(fr, str) and fr.strip():
                payload = html_to_delta(fr)
            else:
                payload = {"ops": []}
            return ChatbotFinalEditData(final_response=payload).model_dump()

        return ChatbotExceptionData(final_response=str(fr), exception_final_response=str(fr)).model_dump()

    async def request_llm(
            self,
            action: str,
            user_id: str,
            document_id: str = "temp_doc",
            session_id: Optional[str] = None,
            query: Optional[str] = None,
            document_html: Optional[str] = None,
            delta_document: Optional[QuillDelta] = None,
            json_document: Optional[list] = None,
            topic_id: Optional[str] = None,
            negative_id: Optional[str] = None,
            style_profile: Optional[str] = None,
            ban_word_list: Optional[list] = None,
            ban_context: Optional[Any] = None,
    ) -> ChatbotResponse:
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request"

        # 1. 식별자 및 Redis 키 설정 (통일된 키 형식)
        document_session_id = session_id or str(uuid.uuid4())
        session_key = f"{user_id}:{document_id}:{document_session_id}"
        chatbot_redis_key = f"dialog:{session_key}"

        # 2. [Redis 저장] 유저 질문/액션 기록
        user_content = delta_document if isinstance(delta_document, dict) else (query or f"Action: {action}")
        user_message = json.dumps({
            "role": "user",
            "content": user_content,
            "action": action,
            "timestamp": datetime.datetime.now().isoformat()
        }, default=str, ensure_ascii=False)
        await self.redis_client.right_push(key=chatbot_redis_key, data=user_message)

        # 3. AI 서버 통신
        try:
            req = ChatbotCallRequest(
                action=action, thread_id=session_key, query=query,
                document=document_html, delta_document=delta_document,
                json_document=json_document,
                topic_id=topic_id, negative_id=negative_id,
                style_profile=style_profile,
                ban_word_list=ban_word_list,
                ban_context=ban_context,
            )

            client = _get_http_client()
            response = await client.post(target_url, json=req.to_payload())
            response.raise_for_status()
            result = response.json()

            # 4. response_type 정규화 후 직렬화
            RESPONSE_TYPE_MAP = {
                "selection_negative_sentence": "negative_selection",
                "selection_negative_topic": "negative_selection",
            }
            response_type = result.get("response_type", "exception")
            response_type = RESPONSE_TYPE_MAP.get(response_type, response_type)
            serialized_data = await self.serialize_llm_data(response_type, result.get("data"))

            # 5. [Redis 저장] AI 응답 기록
            ai_message = json.dumps({
                "role": "assistant",
                "response_type": response_type,
                "content": serialized_data,
                "title": result.get("title", ""),
                "timestamp": datetime.datetime.now().isoformat()
            }, default=str, ensure_ascii=False)
            await self.redis_client.right_push(key=chatbot_redis_key, data=ai_message)

            # 6. 세션 관리 및 응답 반환
            if action == "first" and not await self.repo.check_session_exists(session_key):
                await self.repo.generate_chat_session(
                    session_id=session_key, user_id=user_id,
                    document_id=document_id, title=result.get("title") or "새로운 대화"
                )

            # session_id를 data 안에도 포함 (프론트 스펙: data.session_id)
            serialized_data["session_id"] = document_session_id

            return ChatbotResponse(
                status="success", response_type=response_type, data=serialized_data,
                message=result.get("message"), title=result.get("title") or "",
                session_id=document_session_id,
            )

        except httpx.TimeoutException:
            return self._build_exception_response("AI 서버 응답 타임아웃 (60초)", "timeout")
        except httpx.ConnectError:
            return self._build_exception_response("AI 서버에 연결할 수 없습니다", "connection_error")
        except httpx.HTTPStatusError as e:
            return self._build_exception_response(f"AI 서버 오류: {e.response.status_code}", "ai_server_error")
        except json.JSONDecodeError:
            return self._build_exception_response("AI 서버 응답 형식 오류", "invalid_response")
        except Exception as e:
            return self._build_exception_response(str(e), "exception")

    async def request_editor_selection(self, request, user_id: str) -> Dict[str, Any]:
        """드래그 선택 편집 요청을 AI 서버의 /chatbot/editor/request로 프록시."""
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/editor/request"
        payload = request.model_dump(exclude_none=True)
        # AI 서버는 schema_version "1.0"/"1.1"을 요구함 (editor-delta flow 진입 조건)
        if "schema_version" not in payload:
            payload["schema_version"] = "1.0"

        try:
            client = _get_http_client()
            response = await client.post(target_url, json=payload)
            response.raise_for_status()
            return response.json()
        except httpx.TimeoutException:
            return {"operation": "error", "edits": [], "explain": "AI 서버 응답 타임아웃"}
        except httpx.ConnectError:
            return {"operation": "error", "edits": [], "explain": "AI 서버에 연결할 수 없습니다"}
        except httpx.HTTPStatusError as e:
            return {"operation": "error", "edits": [], "explain": f"AI 서버 오류: {e.response.status_code}"}
        except Exception as e:
            return {"operation": "error", "edits": [], "explain": str(e)}

    async def get_response_list(self, user_id: str, document_id: str, session_id: str):
        """특정 세션의 전체 대화 내역 조회 (rpush로 저장된 리스트를 lrange로 조회)"""
        chatbot_key = f"dialog:{user_id}:{document_id}:{session_id}"
        raw_list = await self.redis_client.get_list_data(key=chatbot_key)
        if not raw_list:
            return []
        result = []
        for item in raw_list:
            try:
                result.append(json.loads(item) if isinstance(item, (str, bytes)) else item)
            except (json.JSONDecodeError, TypeError):
                result.append(item)
        return result

    async def delete_dialog_by_document(self, document_id: str):
        """문서 삭제 시 해당 문서의 모든 대화 내역(Redis + DB) 정리"""
        # 1. DB에서 세션 삭제하고 session_id 목록 확보
        session_ids = await self.repo.delete_sessions_by_document(document_id=str(document_id))

        # 2. Redis에서 대화 내역 삭제 (키 패턴: dialog:*:{document_id}:*)
        for sid in session_ids:
            redis_key = f"dialog:{sid}"
            try:
                await self.redis_client.delete_redis_data(redis_key)
            except Exception:
                pass

        return len(session_ids)

    def _build_exception_response(self, message: str, response_type: str) -> ChatbotResponse:
        return ChatbotResponse(
            status="error", response_type=response_type,
            data=ChatbotExceptionData(final_response=message, exception_final_response=message).model_dump(),
            message=message
        )