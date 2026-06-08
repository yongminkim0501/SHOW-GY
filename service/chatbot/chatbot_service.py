import json
import logging
import uuid
import httpx
import datetime
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)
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
from service.document.converter.document_converter import html_to_delta

# 공유 httpx 클라이언트 (커넥션 풀 재사용)
_shared_http_client: Optional[httpx.AsyncClient] = None


def _get_http_client() -> httpx.AsyncClient:
    global _shared_http_client
    if _shared_http_client is None or _shared_http_client.is_closed:
        _shared_http_client = httpx.AsyncClient(
            timeout=300.0,  # QA: Gemini + LangGraph 다단계 처리 60s 초과 사례 다수. 운영 시 재검토.
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _shared_http_client


# "팀장 스타일 적용" 트리거 — 사용자 query가 이 패턴을 포함하면
# 후처리 단계에서 format_hints / pdf_style_hint를 응답에 주입한다.
_LEADER_STYLE_TRIGGERS = (
    "팀장 스타일",
    "팀장님 스타일",
    "팀장스타일",
    "팀장님스타일",
    "팀장 톤",
    "팀장님 톤",
    "팀장 어조",
    "@@팀장",
    "@팀장",
    "leader style",
    "leader's style",
    "approver style",
)


def _is_leader_style_request(query: Optional[str]) -> bool:
    if not query:
        return False
    q = query.lower()
    return any(t.lower() in q for t in _LEADER_STYLE_TRIGGERS)


class ChatBotService:
    def __init__(self, repo, document_service, redis_client):
        self.repo = repo
        self.document_service = document_service
        self.redis_client = redis_client

    async def hydrate_request_context(
        self,
        ban_repo,
        document_id: str,
        style_profile: Optional[str],
        ban_word_list: Optional[list],
        ban_context: Optional[Any],
        team_rule: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """라우터가 받은 ChatbotCallRequest 에 빠진 컨텍스트(스타일/금칙어/금칙 문맥/팀장 명시 규칙)를
        문서 승인자 기준으로 자동 채워서 반환. 어떤 조회 실패도 호출을 막지 않음 (warning만).

        team_rule 은 ApproverPreference.accumulated_data.team_rule (JSON) 에서 가져온다.
        구조 예: {"paragraph_structure": "두괄식", "formality_level": "격식",
                 "sentence_length": "중문", "response_format": "..."}
        """
        if not document_id or not str(document_id).isdigit():
            return {
                "style_profile": style_profile,
                "ban_word_list": ban_word_list,
                "ban_context": ban_context,
                "team_rule": team_rule,
                "approver_id": None,
            }
        approver_id = None
        try:
            approver_id = await self.document_service.repo.get_approver_id_by_document(int(document_id))
            if approver_id:
                if not style_profile:
                    style_profile = await self.document_service.get_style_profile_by_document(int(document_id))
                if ban_word_list is None:
                    ban_word_list = await ban_repo.get_ban_word_list(approver_id=approver_id)
                if ban_context is None:
                    ban_context = await ban_repo.get_ban_context(approver_id=approver_id)
                if team_rule is None:
                    team_rule = await self._fetch_team_rule(approver_id=approver_id)
        except Exception as e:
            logger.warning(
                f"[chatbot/call] approver 컨텍스트 조회 실패 doc_id={document_id}: "
                f"{type(e).__name__}: {e}"
            )
        return {
            "style_profile": style_profile,
            "ban_word_list": ban_word_list,
            "ban_context": ban_context,
            "team_rule": team_rule,
            "approver_id": approver_id,
        }

    async def _fetch_team_rule(self, approver_id: str) -> Optional[Dict[str, Any]]:
        """ApproverPreference.accumulated_data.team_rule JSON 조각을 그대로 반환.
        없으면 None.
        """
        try:
            from sqlalchemy import select
            from models import ApproverPreference
            # DocumentRepository 는 의존성 주입으로 받은 AsyncSession 을 self.db 로 보관.
            # 별도 session_maker 가 없으므로 그 세션을 그대로 사용.
            session = self.document_service.repo.db
            stmt = select(ApproverPreference).where(
                ApproverPreference.approver_id == approver_id
            )
            pref = (await session.execute(stmt)).scalars().first()
            if not pref or not isinstance(pref.accumulated_data, dict):
                return None
            tr = pref.accumulated_data.get("team_rule")
            return tr if isinstance(tr, dict) else None
        except Exception as e:
            logger.warning(f"[chatbot/call] team_rule 조회 실패: {type(e).__name__}: {e}")
            return None

    @staticmethod
    async def serialize_llm_data(response_type: str, data: Any) -> Dict[str, Any]:
        """AI 서버의 응답 데이터를 서비스 규격에 맞게 직렬화"""
        if not data:
            return ChatbotExceptionData(final_response="데이터가 없습니다.").model_dump()

        fr = data.get("final_response") if isinstance(data, dict) else data

        if response_type == "selection_main_topic":
            ref_sources = []
            if isinstance(data, dict):
                ref_sources = data.get("reference_sources") or []
            return ChatbotMainTopicData(
                final_response=fr if isinstance(fr, list) else [],
                reference_sources=ref_sources if isinstance(ref_sources, list) else [],
            ).model_dump()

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

        if response_type == "apply_document":
            # AI 의 apply_last_suggestion_tool 결과 — 채팅 explain + revised_document 둘 다 전달
            revised = ""
            if isinstance(data, dict):
                revised = data.get("revised_document") or ""
            return {
                "final_response": fr if isinstance(fr, str) else str(fr or ""),
                "revised_document": revised,
            }

        if response_type in ("final_edit", "edit_document"):
            # AI가 HTML 문자열로 반환하면 Quill Delta로 변환 (fallback용)
            if isinstance(fr, dict) and "ops" in fr:
                payload = fr
            elif isinstance(fr, str) and fr.strip():
                payload = html_to_delta(fr)
            else:
                payload = {"ops": []}

            # 삭제/수정된 문장 정보 추출 (프론트에서 surgical 편집용)
            removed = []
            edited = []
            if isinstance(data, dict):
                removed = data.get("removed_sentences") or []
                edited = data.get("edited_sentences") or []
            return ChatbotFinalEditData(
                final_response=payload,
                removed_sentences=removed,
                edited_sentences=edited,
            ).model_dump()

        # 폴백 (general_chat 포함): final_response 와 함께 feedback_items / reference_sources 도 전달.
        result = ChatbotExceptionData(final_response=str(fr), exception_final_response=str(fr)).model_dump()
        if isinstance(data, dict):
            feedback_items = data.get("feedback_items")
            if isinstance(feedback_items, list) and feedback_items:
                result["feedback_items"] = feedback_items
            refs = data.get("reference_sources")
            if isinstance(refs, list) and refs:
                result["reference_sources"] = refs
        return result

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
            input_docs: Optional[str] = None,
            input_docs_kind: Optional[str] = None,
            team_rule: Optional[Dict[str, Any]] = None,
            approver_id: Optional[str] = None,
    ) -> ChatbotResponse:
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request"

        # 1. 식별자 및 Redis 키 설정 (통일된 키 형식)
        document_session_id = session_id or str(uuid.uuid4())
        session_key = f"{user_id}:{document_id}:{document_session_id}"
        chatbot_redis_key = f"dialog:{session_key}"

        # 2. [Redis 저장] 유저 질문/액션 기록
        # Redis 에 저장하는 user content 는 *사용자가 입력한 query* 만 — delta_document/본문 JSON 은
        # 동일 턴에 별도로 전달되는 컨텍스트일 뿐, 사용자 메시지 풍선의 본문이 아니다.
        # query 가 비면 action 라벨로 폴백.
        query_text = (query or "").strip()
        user_content = query_text if query_text else f"Action: {action}"
        user_message = json.dumps({
            "role": "user",
            "content": user_content,
            "action": action,
            "has_attached_document": isinstance(delta_document, dict),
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
                input_docs=input_docs,
                input_docs_kind=input_docs_kind,
                team_rule=team_rule,
                approver_id=approver_id,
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

            # 4-A. "팀장 스타일 적용" 트리거 후처리
            #   - 편집(final_edit/edit_document) 응답이고 query에 트리거가 있으면
            #     팀장 누적 스타일을 끌어와서 format_hints + pdf_style_hint 주입
            #   - 프론트는 format_hints(폰트)를 quill.formatText로 즉시 적용,
            #     pdf_style_hint(여백)는 에디터 여백에 실제 적용 → PDF 내보내기에 반영
            #     (단, 사용자가 여백을 직접 조정한 경우엔 덮어쓰지 않음)
            if (
                response_type in ("final_edit", "edit_document")
                and _is_leader_style_request(query)
                and document_id
                and str(document_id).isdigit()
            ):
                try:
                    leader_hints = await self._fetch_leader_style_hints(int(document_id))
                    if leader_hints:
                        if leader_hints.get("format_hints"):
                            serialized_data["format_hints"] = leader_hints["format_hints"]
                        if leader_hints.get("pdf_style_hint"):
                            serialized_data["pdf_style_hint"] = leader_hints["pdf_style_hint"]
                except Exception as hint_err:
                    logger.warning(
                        f"[chatbot] 팀장 스타일 hint 주입 실패 doc_id={document_id}: "
                        f"{type(hint_err).__name__}: {hint_err}"
                    )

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

    # ─────────────────────────────────────────────────────────
    # 스트림 모드 — AI 의 SSE 응답을 그대로 frontend 로 forward.
    # 토큰 누적 + final 시점에 Redis 저장 / 세션 생성 / serialize 수행.
    # ─────────────────────────────────────────────────────────
    async def process_chatbot_call_stream(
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
            input_docs: Optional[str] = None,
            input_docs_kind: Optional[str] = None,
            team_rule: Optional[Dict[str, Any]] = None,
            approver_id: Optional[str] = None,
    ):
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request/astream"

        document_session_id = session_id or str(uuid.uuid4())
        session_key = f"{user_id}:{document_id}:{document_session_id}"
        chatbot_redis_key = f"dialog:{session_key}"

        # stream 경로 — query string 만 저장 (delta_document 본문 JSON 은 user content 가 아니다)
        query_text = (query or "").strip()
        user_content = query_text if query_text else f"Action: {action}"
        user_message = json.dumps({
            "role": "user", "content": user_content, "action": action,
            "has_attached_document": isinstance(delta_document, dict),
            "timestamp": datetime.datetime.now().isoformat()
        }, default=str, ensure_ascii=False)
        await self.redis_client.right_push(key=chatbot_redis_key, data=user_message)

        req = ChatbotCallRequest(
            action=action, thread_id=session_key, query=query,
            document=document_html, delta_document=delta_document,
            json_document=json_document, topic_id=topic_id, negative_id=negative_id,
            style_profile=style_profile, ban_word_list=ban_word_list, ban_context=ban_context,
            input_docs=input_docs, input_docs_kind=input_docs_kind, team_rule=team_rule,
            approver_id=approver_id,
        )

        # 처음에 session_id 알림 — frontend 가 후속 호출에 활용
        yield f"data: {json.dumps({'type': 'session', 'session_id': document_session_id}, ensure_ascii=False)}\n\n"

        RESPONSE_TYPE_MAP = {
            "selection_negative_sentence": "negative_selection",
            "selection_negative_topic": "negative_selection",
        }

        try:
            client = _get_http_client()
            async with client.stream("POST", target_url, json=req.to_payload(), timeout=300) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    payload = line[6:]
                    if payload == "[DONE]":
                        yield "data: [DONE]\n\n"
                        break
                    try:
                        event = json.loads(payload)
                    except Exception:
                        continue
                    t = event.get("type")
                    if t in ("token", "tool", "step", "error"):
                        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                    elif t == "final":
                        raw_response_type = event.get("response_type", "general_chat") or "general_chat"
                        response_type = RESPONSE_TYPE_MAP.get(raw_response_type, raw_response_type)
                        raw_data = event.get("data") or {}
                        final_title = event.get("title") or ""
                        try:
                            serialized_data = await self.serialize_llm_data(response_type, raw_data)
                        except Exception as se:
                            logger.warning(f"[stream] serialize_llm_data 실패: {se}")
                            serialized_data = raw_data if isinstance(raw_data, dict) else {}
                        if isinstance(serialized_data, dict):
                            serialized_data["session_id"] = document_session_id

                        final_event = {
                            "type": "final",
                            "response_type": response_type,
                            "data": serialized_data,
                            "title": final_title,
                        }
                        yield f"data: {json.dumps(final_event, ensure_ascii=False, default=str)}\n\n"

                        # Redis 저장 + 세션 관리
                        try:
                            ai_message = json.dumps({
                                "role": "assistant",
                                "response_type": response_type,
                                "content": serialized_data,
                                "title": final_title,
                                "timestamp": datetime.datetime.now().isoformat()
                            }, default=str, ensure_ascii=False)
                            await self.redis_client.right_push(key=chatbot_redis_key, data=ai_message)
                            if action == "first" and not await self.repo.check_session_exists(session_key):
                                await self.repo.generate_chat_session(
                                    session_id=session_key, user_id=user_id,
                                    document_id=document_id, title=final_title or "새로운 대화"
                                )
                        except Exception as re:
                            logger.warning(f"[stream] Redis/세션 저장 실패: {re}")
        except httpx.HTTPStatusError as e:
            yield f"data: {json.dumps({'type': 'error', 'message': f'AI 서버 오류: {e.response.status_code}'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except httpx.TimeoutException:
            yield f"data: {json.dumps({'type': 'error', 'message': 'AI 서버 응답 타임아웃'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            logger.error(f"[stream] backend forward 예외: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

    async def _fetch_leader_style_hints(self, document_id: int) -> Optional[Dict[str, Any]]:
        """문서의 팀장 누적 스타일에서 format_hints / pdf_style_hint 생성.

        - format_hints(폰트): 에디터에 즉시 적용 (quill.formatText)
        - pdf_style_hint(여백): 에디터 여백에 실제 적용 → PDF 내보내기에 반영
          (프론트가 setMargins; 사용자가 여백을 직접 조정한 경우엔 미적용)
          ※ 페이지 크기는 화면 에디터(고정 A4폭)를 그대로 렌더하는 구조라 적용 불가 → 생성하지 않음.
        """
        repo = self.document_service.repo

        # 문서 → 승인자 → 누적 데이터
        approver_id = await repo.get_approver_id_by_document(document_id)
        if not approver_id:
            return None

        # ApproverPreference 조회 (raw)
        from sqlalchemy import select as _select
        from models import ApproverPreference as _ApproverPreference

        stmt = _select(_ApproverPreference).where(
            _ApproverPreference.approver_id == approver_id
        )
        result = await repo.db.execute(stmt)
        pref = result.scalars().first()
        if not pref or not pref.accumulated_data or not isinstance(pref.accumulated_data, dict):
            return None

        accumulated = pref.accumulated_data

        # ── format_hints (Quill에 적용 가능한 것만) ──
        format_hints: Dict[str, Any] = {}
        top_fonts = accumulated.get("top_fonts") or []
        if top_fonts:
            format_hints["font"] = top_fonts[0]["name"]

        # ── pdf_style_hint (마진, 페이지 크기) ──
        pdf_style_hint: Dict[str, Any] = {}
        margins = accumulated.get("avg_margins") or {}
        if any(margins.get(k) for k in ("top", "left", "bottom", "right")):
            pdf_style_hint["margins"] = {
                "top": round(float(margins.get("top", 0))),
                "bottom": round(float(margins.get("bottom", 0))),
                "left": round(float(margins.get("left", 0))),
                "right": round(float(margins.get("right", 0))),
            }
        # 페이지 크기(pageSize)는 의도적으로 생성하지 않는다 — PDF 내보내기가 화면
        # 에디터(고정 A4 794px 폭)를 그대로 캡처하는 구조라 다른 페이지 크기를 적용할
        # 수단이 없고, 적용을 흉내내면 정중앙 정렬이 깨진다. (avg_margins 여백만 적용)

        if not format_hints and not pdf_style_hint:
            return None

        return {
            "format_hints": format_hints or None,
            "pdf_style_hint": pdf_style_hint or None,
        }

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

    async def get_response_list(self, user_id: str, document_id: str, session_id: str, max_items: int = 200):
        """특정 세션의 대화 내역 조회 (최근 max_items건, 메모리 보호).

        session_id 가 'user:doc:uuid' 전체 형식이면 그걸 그대로 키로 사용 (family 통합에서 필요 —
        url 의 document_id 가 원본이고 실제 세션은 자식 작업본의 것일 수 있음).
        그 외(짧은 uuid)면 url document_id 와 결합."""
        sid = session_id or ""
        if sid.count(":") >= 2:
            # 'user:doc:uuid' 형태 → 그대로
            chatbot_key = f"dialog:{sid}"
        else:
            chatbot_key = f"dialog:{user_id}:{document_id}:{sid}"
        raw_list = await self.redis_client.get_list_data(key=chatbot_key)
        if not raw_list:
            return []
        # 긴 세션 보호: 최근 N건만
        trimmed = raw_list[-max_items:] if len(raw_list) > max_items else raw_list
        result = []
        for item in trimmed:
            try:
                result.append(json.loads(item) if isinstance(item, (str, bytes)) else item)
            except (json.JSONDecodeError, TypeError):
                result.append(item)
        return result

    async def delete_dialog_by_document(self, document_id: str):
        """문서 삭제 시 해당 문서의 모든 대화 내역(Redis + DB + AI 체크포인트) 정리"""
        # 1. DB에서 세션 삭제하고 session_id 목록 확보
        session_ids = await self.repo.delete_sessions_by_document(document_id=str(document_id))

        # 2. Redis에서 대화 내역 삭제 (키 패턴: dialog:{session_key})
        for sid in session_ids:
            redis_key = f"dialog:{sid}"
            try:
                await self.redis_client.delete_redis_data(redis_key)
            except Exception as e:
                logger.warning(
                    f"[chatbot] Redis 세션 삭제 실패 key={redis_key}: {type(e).__name__}: {e}"
                )

        # 3. AI 서버에 LangGraph 체크포인트 정리 요청 (실패해도 백엔드 흐름은 계속)
        if session_ids:
            try:
                cleanup_url = f"{settings.SERVER_URL}/api/v1/chatbot/cleanup-sessions"
                client = _get_http_client()
                resp = await client.post(
                    cleanup_url,
                    json={"thread_ids": session_ids},
                    timeout=10.0,
                )
                if resp.status_code != 200:
                    logger.warning(
                        f"[chatbot] AI cleanup 응답 비정상: status={resp.status_code} body={resp.text[:200]}"
                    )
            except Exception as e:
                logger.warning(
                    f"[chatbot] AI cleanup 호출 실패: {type(e).__name__}: {e}"
                )

        return len(session_ids)

    def _build_exception_response(self, message: str, response_type: str) -> ChatbotResponse:
        return ChatbotResponse(
            status="error", response_type=response_type,
            data=ChatbotExceptionData(final_response=message, exception_final_response=message).model_dump(),
            message=message
        )