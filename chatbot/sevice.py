import re
import logging
from typing import Any, Dict, Tuple

from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate

from core.exceptions import ActionError

logger = logging.getLogger(__name__)
from schemas.schema import ChatRequest, LLMResponse
from chatbot.config.model_router import get_chat_model
from chatbot.workflows.workflow import app as langgraph_app

SUPPORTED_INTENTS = {"rewrite", "summarize", "insert", "delete", "tone_change"}

# 명시 intent가 없거나 비정상 값일 때 user_request로 추론하기 위한 키워드
INTENT_INFER_KEYWORDS = {
    "tone_change": ("tone_change", "tone", "말투", "톤", "어조", "격식", "존댓말", "반말"),
    "delete": ("delete", "삭제", "제거", "지워", "remove"),
    "insert": ("insert", "추가", "삽입", "넣어", "덧붙"),
    "summarize": ("summarize", "summary", "요약"),
    "rewrite": ("rewrite", "재작성", "수정", "교정", "다듬", "바꿔", "고쳐", "간결", "자연스럽"),
}

INTENT_ALIASES = {
    "tonechange": "tone_change",
    "tone-change": "tone_change",
    "tone_change": "tone_change",
    "style": "tone_change",
    "tone": "tone_change",
    "요약": "summarize",
    "summary": "summarize",
    "summarize": "summarize",
    "insert": "insert",
    "추가": "insert",
    "삽입": "insert",
    "delete": "delete",
    "remove": "delete",
    "삭제": "delete",
    "rewrite": "rewrite",
    "재작성": "rewrite",
    "교정": "rewrite",
}


delta_edit_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """당신은 Quill 에디터 선택 영역 편집기입니다.
입력으로 intent, 사용자 요청, 선택 문장, 선택 전후 문맥이 주어집니다.

규칙:
1) 결과는 편집된 "문장 텍스트"만 출력합니다.
2) JSON/마크다운/코드블록/설명문/따옴표를 절대 포함하지 않습니다.
3) intent별 동작:
- rewrite: 의미 유지 + 더 간결하고 자연스럽게
- summarize: 핵심만 남겨 더 짧게
- tone_change: 의미 유지 + 요청 톤으로 변경
- insert: 선택 문장 문맥상 자연스럽게 들어갈 한 문장 생성
- delete: 빈 문자열 출력
""",
    ),
    (
        "human",
        """intent: {intent}
user_request: {user_request}
before_text: {before_text}
selected_text: {selected_text}
after_text: {after_text}
""",
    ),
])


def _is_editor_delta_request(request: ChatRequest) -> bool:
    return (
        request.doc is not None
        and request.doc.delta is not None
        and request.user_request is not None
        and request.cursor is not None
    )


def resolve_request_mode(request: ChatRequest) -> str:
    if request.mode in {"chat", "editor"}:
        return request.mode
    if request.schema_version in {"1.0", "1.1"}:
        return "editor"
    if _is_editor_delta_request(request):
        return "editor"
    return "chat"


def _normalize_intent(request: ChatRequest) -> str:
    # 1) 프론트가 명시한 intent를 최우선으로 신뢰
    explicit = ((request.intent or "").strip().lower()).replace(" ", "_")
    if explicit in SUPPORTED_INTENTS:
        return explicit
    if explicit in INTENT_ALIASES:
        return INTENT_ALIASES[explicit]

    # 2) intent가 없거나 비정상일 때 user_request로 추론
    user_req = (request.user_request or "").strip().lower()
    for intent, keywords in INTENT_INFER_KEYWORDS.items():
        if any(keyword in user_req for keyword in keywords):
            return intent

    # 3) 마지막 폴백은 rewrite
    return "rewrite"


def _safe_non_negative_int(value: Any) -> int:
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return 0


def _resolve_index_length(request: ChatRequest) -> Tuple[int, int]:
    if not request.cursor:
        return 0, 0
    return (
        _safe_non_negative_int(request.cursor.range.index),
        _safe_non_negative_int(request.cursor.range.length),
    )


def _flatten_plain_text_from_delta(request: ChatRequest) -> str:
    if not request.doc or not request.doc.delta:
        return ""

    parts = []
    for op in request.doc.delta.ops:
        if not isinstance(op, dict):
            continue
        inserted = op.get("insert")
        if isinstance(inserted, str):
            parts.append(inserted)
        elif isinstance(inserted, dict):
            parts.append("\uFFFC")
    return "".join(parts)


def _resolve_selected_text(request: ChatRequest, index: int, length: int) -> str:
    if request.context and request.context.selected_text:
        return request.context.selected_text

    if length <= 0:
        return ""

    plain_text = _flatten_plain_text_from_delta(request)
    if not plain_text:
        return ""
    return plain_text[index:index + length]


def _clean_generated_text(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.strip("`").strip()
    text = re.sub(r"^json\s*", "", text, flags=re.IGNORECASE).strip()
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        text = text[1:-1].strip()
    return text


async def _generate_edited_text(
    intent: str,
    user_request: str,
    selected_text: str,
    before_text: str,
    after_text: str,
) -> str:
    if intent == "delete":
        return ""
    if intent in {"rewrite", "summarize", "tone_change"} and not selected_text.strip():
        return ""

    try:
        chain = delta_edit_prompt | get_chat_model("editor_delta")
        response = await chain.ainvoke(
            {
                "intent": intent,
                "user_request": user_request,
                "before_text": before_text,
                "selected_text": selected_text,
                "after_text": after_text,
            }
        )
        generated = response.content if hasattr(response, "content") else str(response)
        cleaned = _clean_generated_text(generated)
    except Exception:
        cleaned = ""

    if cleaned:
        return cleaned

    # LLM 실패 시 안전한 폴백
    if intent in {"rewrite", "summarize", "tone_change"}:
        return selected_text
    return ""


def _build_delta_ops(index: int, length: int, intent: str, insert_text: str) -> list[dict]:
    ops: list[dict] = []
    # insert는 선택 구간 "뒤"에 붙이는 것을 기본 동작으로 설정
    retain_offset = index + length if intent == "insert" and length > 0 else index
    if retain_offset > 0:
        ops.append({"retain": retain_offset})

    if intent in {"rewrite", "summarize", "tone_change", "delete"} and length > 0:
        ops.append({"delete": length})

    if intent != "delete" and insert_text:
        ops.append({"insert": insert_text})
    return ops


def _operation_name_by_intent(intent: str) -> str:
    mapping = {
        "rewrite": "rewrite_selection",
        "summarize": "summarize_selection",
        "insert": "insert_text",
        "delete": "delete_selection",
        "tone_change": "tone_change_selection",
    }
    return mapping.get(intent, "rewrite_selection")


def _explain_by_intent(intent: str) -> str:
    mapping = {
        "rewrite": "선택 문장을 의미는 유지한 채 더 간결하고 자연스럽게 다듬었습니다.",
        "summarize": "선택 문장의 핵심 의미를 유지하고 더 짧게 요약했습니다.",
        "insert": "현재 문맥에 맞는 문장을 삽입했습니다.",
        "delete": "선택 문장을 삭제했습니다.",
        "tone_change": "선택 문장의 의미를 유지하면서 요청한 톤으로 변경했습니다.",
    }
    return mapping.get(intent, "선택 문장을 편집했습니다.")


async def handle_editor_delta_request(request: ChatRequest) -> Dict[str, Any]:
    intent = _normalize_intent(request)
    index, length = _resolve_index_length(request)
    selected_text = _resolve_selected_text(request, index, length)

    if length == 0 and selected_text and intent in {"rewrite", "summarize", "tone_change", "delete"}:
        length = len(selected_text)

    # 선택 텍스트가 필수인 intent는 no-op으로 방어 처리
    if intent in {"rewrite", "summarize", "tone_change", "delete"} and (length <= 0 and not selected_text):
        return {
            "operation": _operation_name_by_intent(intent),
            "edits": [
                {
                    "type": "apply_delta",
                    "delta": {
                        "ops": [{"retain": index}]
                    },
                }
            ],
            "explain": "선택 영역이 없어 편집하지 않았습니다. 문장을 드래그한 뒤 다시 시도해주세요.",
        }

    before_text = request.context.before_text if request.context else ""
    after_text = request.context.after_text if request.context else ""
    insert_text = await _generate_edited_text(
        intent=intent,
        user_request=request.user_request or "",
        selected_text=selected_text,
        before_text=before_text,
        after_text=after_text,
    )

    if intent in {"rewrite", "summarize", "tone_change"} and not insert_text:
        insert_text = selected_text

    ops = _build_delta_ops(index=index, length=length, intent=intent, insert_text=insert_text)
    if not ops:
        # 최소한 클라이언트가 처리 가능한 no-op 형태 보장
        ops = [{"retain": index}]

    return {
        "operation": _operation_name_by_intent(intent),
        "edits": [
            {
                "type": "apply_delta",
                "delta": {
                    "ops": ops
                },
            }
        ],
        "explain": _explain_by_intent(intent),
    }


async def chatbot_editor_request(request: ChatRequest) -> Dict[str, Any]:
    if not _is_editor_delta_request(request):
        raise ActionError()
    return await handle_editor_delta_request(request)


def _delta_to_sentence_tree(delta: dict) -> list[dict]:
    """Quill Delta → id/content/children 트리 구조 변환 (Redis 저장용)."""
    ops = delta.get("ops", []) if isinstance(delta, dict) else []
    if not ops:
        return []

    # Delta ops에서 텍스트를 문단 단위로 분리
    paragraphs: list[str] = []
    current = []
    for op in ops:
        insert = op.get("insert")
        if not isinstance(insert, str):
            continue
        parts = insert.split("\n")
        for i, part in enumerate(parts):
            if part.strip():
                current.append(part.strip())
            if i < len(parts) - 1 and current:
                paragraphs.append(" ".join(current))
                current = []
    if current:
        paragraphs.append(" ".join(current))

    import uuid
    return [
        {"id": str(uuid.uuid4())[:8], "type": "paragraph", "content": p, "children": []}
        for p in paragraphs if p.strip()
    ]


async def first_action(request, config):
    # delta_document가 있으면 트리 구조로 변환, 아니면 json_document 사용
    if request.delta_document:
        html_list = _delta_to_sentence_tree(request.delta_document)
    elif request.json_document:
        html_list = request.json_document
    else:
        html_list = []

    # 기존 세션 재사용 여부 확인: thread_id로 이전 상태가 존재하면 이미 문서 분석 맥락 안에 있음
    # → input_check를 True로 설정하여 임베딩 유사도 체크 우회 (세션 내 대화형 메시지 허용)
    is_existing_session = False
    try:
        existing_state = await langgraph_app.aget_state(config)
        if existing_state and existing_state.values:
            is_existing_session = True
    except Exception:
        pass

    initial_state = {
        "data": request.document or "",
        "iteration_count": 0,
        "html_list": html_list,  # 파싱된 트리 구조
        "query": request.query or "",
        "document": request.document or "",  # 원본 HTML (참고용)
        "messages": [HumanMessage(content=request.query or "")],
        # 이전 세션 워크플로우 상태 초기화 (대화 히스토리는 messages에 유지)
        "response_type": "",
        "action": "",
        "classification": "first",
        "final_response": None,
        "final_edit_response": None,
        "selected_topic_id": "",
        # 기존 세션이면 input_check 우회 (이미 문서 분석 맥락 안에 있으므로)
        "input_check": True if is_existing_session else False,
        # 백엔드에서 전달받은 팀장 설정
        "style_profile": getattr(request, "style_profile", None) or "",
        "ban_word_list": getattr(request, "ban_word_list", None) or [],
        "ban_context": getattr(request, "ban_context", None),
        "team_rule": getattr(request, "team_rule", None) or {},
    }
    final_state = await langgraph_app.ainvoke(initial_state, config=config)
    
    # final_state에서 response_type 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state
    
    # 주제문 데이터 확인 및 response_type 강제 설정
    # exception으로 갔어도 주제문이 생성되었다면 주제문을 우선 표시
    if isinstance(state_data, dict):
        final_response = state_data.get("final_response", [])
        
        # final_response가 리스트이고 주제문 데이터가 있는 경우
        if isinstance(final_response, list) and len(final_response) > 0:
            # 주제문 데이터 구조 확인 (key_id, main_topic_sentence 등이 있는지)
            if len(final_response) > 0 and isinstance(final_response[0], dict):
                if "main_topic_sentence" in final_response[0] or "topic" in final_response[0]:
                    response_type = "selection_main_topic"
        
        # final_response가 문자열인 경우 (exception에서 온 err_msg)
        # 이 경우 response_type이 "exception"이지만, 실제로는 주제문이 생성되었을 수 있음
        # LangGraph checkpoint에서 이전 상태를 확인해야 하지만, 더 간단하게 처리
        # state_data의 다른 필드에서 주제문 찾기 시도는 어려우므로,
        # 일단 response_type이 "exception"이고 final_response가 문자열이면 그대로 둠
        # 프론트엔드에서 주제문을 찾도록 하는 것이 더 나을 수 있음
    
    return {
        "status": "success", 
        "response_type": response_type,
        "data": state_data
    }

async def selection_main_topic(request, config):
    # 방어: 체크포인트가 없으면(다른 thread_id 또는 stale 세션) 임의로 그래프 처음부터 돌리지 말고
    # 즉시 명확한 에러 반환. 사용자가 "주제 선택" UI를 누르려면 이전에 주제문 생성이 완료된 상태여야 함.
    pre_state = await langgraph_app.aget_state(config)
    pre_values = pre_state.values if hasattr(pre_state, "values") else pre_state
    if not isinstance(pre_values, dict) or not pre_values:
        logger.warning(f"[주제문] selection_main_topic: 체크포인트 없음. config={config}")
        return {
            "status": "error",
            "response_type": "exception",
            "data": {
                "response_type": "exception",
                "final_response": "이전 챗봇 컨텍스트를 찾을 수 없습니다. 문서를 다시 불러오거나 새로 질문해주세요.",
            },
        }

    await langgraph_app.aupdate_state(
        config,
        {
            "selected_topic_id": request.topic_id.strip('"') if request.topic_id else "",
            "action": "negative_selection",  # 다음 단계로 진행 (라우터 키와 일치)
            "response_type": "",  # 이전 응답 타입 제거 → dispatcher가 action으로 negative_selection 분기
        },
        as_node="selection_main_topic"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)

    # final_state에서 response_type 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state

    # 부정문 응답 시 state 구조 확인용 로그
    fr = state_data.get("final_response") if isinstance(state_data, dict) else None
    logger.debug(f"[부정문] selection_main_topic 반환 직후: state_data type={type(state_data).__name__}, 'final_response' in state_data={'final_response' in state_data if isinstance(state_data, dict) else 'N/A'}")
    if isinstance(state_data, dict):
        logger.debug(f"[부정문]   state_data.keys()={list(state_data.keys())[:15]}")
    if fr is not None:
        logger.debug(f"[부정문]   final_response type={type(fr).__name__}, isinstance(dict)={isinstance(fr, dict)}, 'negative_sentence_list' in fr={isinstance(fr, dict) and 'negative_sentence_list' in fr}")
        if isinstance(fr, dict):
            nsl = fr.get("negative_sentence_list") or []
            logger.debug(f"[부정문]   negative_sentence_list len={len(nsl)}")

    return {
        "status": "success",
        "response_type": response_type,
        "data": state_data
    }

async def selection_negative_topic(request, config):
    # negative_id가 쉼표 구분 문자열이면 선택된 ID 목록으로 파싱
    raw_ids = request.negative_id or ""
    selected_ids = set()
    for s in raw_ids.split(","):
        s = s.strip()
        if s.isdigit():
            selected_ids.add(int(s))

    # 현재 state에서 negative_sentence_list를 가져와 선택된 ID만 필터링
    current_state = await langgraph_app.aget_state(config)
    state_values = current_state.values if hasattr(current_state, "values") else current_state

    # 방어: 체크포인트가 없거나(다른 thread_id로 들어온 경우 등) 부정문 단계에 도달하지 못한 상태에서
    # 구조화 액션이 들어오면, 임의로 그래프를 처음부터 돌리지 말고 즉시 명확한 에러를 반환한다.
    # (이 케이스는 보통 프론트의 documentId drift 또는 stale 세션에서 발생.)
    if not isinstance(state_values, dict) or not state_values:
        logger.warning(f"[부정문] selection_negative_topic: 체크포인트 없음. config={config}")
        return {
            "status": "error",
            "response_type": "exception",
            "data": {
                "response_type": "exception",
                "final_response": "이전 챗봇 컨텍스트를 찾을 수 없습니다. 문서를 다시 불러오거나 새로 질문해주세요.",
            },
        }

    fr = state_values.get("final_response") if isinstance(state_values, dict) else None
    filtered_negatives = []
    if isinstance(fr, dict):
        nsl = fr.get("negative_sentence_list") or []
        nid = fr.get("negative_id_list") or fr.get("negative_id") or []
        nreason = fr.get("negative_sentence_reason") or []
        for i, sentence in enumerate(nsl):
            neg_id = nid[i] if i < len(nid) else i
            if int(neg_id) in selected_ids:
                filtered_negatives.append({
                    "id": int(neg_id),
                    "sentence": sentence,
                    "reason": nreason[i] if i < len(nreason) else "주제문과 맞지 않은 내용",
                })

    # final_response 안의 negative_sentence_list도 필터링하여 업데이트
    filtered_fr = dict(fr) if isinstance(fr, dict) else {}
    if filtered_negatives:
        filtered_fr["negative_sentence_list"] = [n["sentence"] for n in filtered_negatives]
        filtered_fr["negative_id_list"] = [n["id"] for n in filtered_negatives]
        filtered_fr["negative_id"] = [n["id"] for n in filtered_negatives]
        filtered_fr["negative_sentence_reason"] = [n["reason"] for n in filtered_negatives]

    total = len(fr.get("negative_sentence_list", []) if isinstance(fr, dict) else [])
    logger.debug(f"[부정문] selection_negative_topic: 전체 부정문={total}, 사용자 선택={len(selected_ids)}, 필터링 후={len(filtered_negatives)}")

    await langgraph_app.aupdate_state(
        config,
        {
            "selected_negative_id": raw_ids,
            "final_response": filtered_fr,
            "action": "edit_document",
            "response_type": "",
        },
        as_node="negative_selection"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)

    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state

    return {
        "status": "success",
        "response_type": response_type,
        "data": state_data
    }

async def edit_document(config):
    # 방어: 체크포인트 없으면 즉시 에러. (selection_negative_topic / selection_main_topic 와 동일 사유)
    pre_state = await langgraph_app.aget_state(config)
    pre_values = pre_state.values if hasattr(pre_state, "values") else pre_state
    if not isinstance(pre_values, dict) or not pre_values:
        logger.warning(f"[편집] edit_document: 체크포인트 없음. config={config}")
        return {
            "status": "error",
            "response_type": "exception",
            "data": {
                "response_type": "exception",
                "final_response": "이전 챗봇 컨텍스트를 찾을 수 없습니다. 문서를 다시 불러오거나 새로 질문해주세요.",
            },
        }

    await langgraph_app.aupdate_state(
        config,
        {"action": "edit_document", "response_type": ""},  # response_type 제거 → edit 분기
        as_node="negative_selection"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)

    # 상태에서 최종 결과물 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "final_edit")
        res_data = final_state.get("final_edit_response")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "final_edit")
        res_data = getattr(final_state, "final_edit_response", None)
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state

    return {
        "status": "success", 
        "response_type": response_type,
        "data": {"result": res_data, "state": state_data}
    }

async def exception(config):
    await langgraph_app.aupdate_state(
        config,
        {
            "error_occurred": True,
            "error_message": "사용자가 요청을 취소했거나 알 수 없는 에러가 발생했습니다."
        },
        # 현재 어디에 멈춰있든 dispatcher가 끝난 시점으로 간주하여 route 함수를 태웁니다.
        as_node="dispatcher"
    )
    # 2. 재개하면 decide_route(또는 다른 route함수)가 state["error_occurred"]를 보고 exception 노드로 보냄
    final_state = await langgraph_app.ainvoke(None, config=config)
    
    # final_state에서 response_type 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "exception")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "exception")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state
    
    return {
        "status": "exception", 
        "response_type": response_type,
        "message": "예외 노드로 흐름이 전환되었습니다.", 
        "data": state_data
    }

async def chatbot_request(db, redis_client, request: ChatRequest):
    import time
    from chatbot.metrics import track_action, track_workflow_node
    from chatbot.handlers.simple_handlers import (
        classify_intent, handle_summary, handle_qa, handle_general_chat,
        handle_apply_leader_style, handle_flexible_document_task,
        extract_text_from_delta,
    )

    config = {
        "configurable": {
            "thread_id": request.thread_id or "",
            "redis_client": redis_client,
            "db": db,
        }
    }

    if not request.action:
        raise ActionError()

    track_action(request.action)
    _start = time.time()

    def _doc_text() -> str:
        return extract_text_from_delta(request.delta_document) or (request.document or "")

    async def _dispatch_simple(intent: str):
        """summary/qa/general_chat/apply_leader_style simple handler 호출."""
        query = request.query or ""
        if intent == "SUMMARY":
            return await handle_summary(query, _doc_text())
        if intent == "QA":
            return await handle_qa(query, _doc_text())
        if intent == "GENERAL_CHAT":
            return await handle_general_chat(query)
        if intent == "APPLY_LEADER_STYLE":
            return await handle_apply_leader_style(
                query=query,
                document_text=_doc_text(),
                style_profile=getattr(request, "style_profile", "") or "",
            )
        if intent == "FLEX_DOCUMENT":
            return await handle_flexible_document_task(query, _doc_text())
        return None

    def _is_main_workflow_query(q_lower: str) -> bool:
        main_keywords = ("분석", "주제", "주제문", "메인 토픽", "main topic")
        negative_keywords = ("부정문", "부정적인", "이상한 문장", "어색한 문장", "문제 문장")
        return any(kw in q_lower for kw in main_keywords + negative_keywords)

    def _is_flexible_document_query(q_lower: str) -> bool:
        flex_keywords = (
            "요약", "줄여", "핵심", "정리", "찾아", "검색", "알려", "설명",
            "추가", "넣어", "보완", "늘려", "확장", "초안",
            "수정", "고쳐", "다듬", "바꿔", "재작성", "다시 써", "자연스럽",
        )
        return any(kw in q_lower for kw in flex_keywords)

    if request.action == "summary":
        response = await _dispatch_simple("SUMMARY")
    elif request.action == "qa":
        response = await _dispatch_simple("QA")
    elif request.action == "general_chat":
        response = await _dispatch_simple("GENERAL_CHAT")

    elif request.action == "first":
        # first action: 2단계 분류로 불필요한 LLM 호출 제거
        # Step 1: 키워드 빠른 매칭 (LLM 호출 없이 simple handler 대상 판별)
        from chatbot.handlers.simple_handlers import _LEADER_STYLE_KEYWORDS
        q = (request.query or "").strip()
        q_lower = q.lower()

        fast_intent = None
        # 팀장 스타일 — 키워드 즉시 매칭
        if any(k.lower() in q_lower for k in _LEADER_STYLE_KEYWORDS):
            fast_intent = "APPLY_LEADER_STYLE"
        # 인사/감사 패턴
        elif q_lower in ("안녕", "안녕하세요", "고마워", "감사", "도움말", "help"):
            fast_intent = "GENERAL_CHAT"
        # 워크플로우 직행 패턴: 주제문/부정문처럼 UI 선택이 필요한 메인 로직만 태운다.
        elif _is_main_workflow_query(q_lower):
            fast_intent = "WORKFLOW"
        # 자유 문서 작업: 요약/검색/수정/추가 등은 Claude/LangChain fallback으로 처리한다.
        elif _is_flexible_document_query(q_lower):
            fast_intent = "FLEX_DOCUMENT"

        if fast_intent == "WORKFLOW":
            # 워크플로우 직행 — classify_intent 스킵
            response = await first_action(request=request, config=config)
        elif fast_intent:
            # 키워드 매칭 성공 → LLM 호출 없이 simple handler
            simple_response = await _dispatch_simple(fast_intent)
            response = simple_response if simple_response is not None else await first_action(
                request=request, config=config
            )
        else:
            # 애매한 query → LLM 분류 필요
            intent = await classify_intent(q)
            if intent in ("SUMMARY", "QA", "GENERAL_CHAT", "APPLY_LEADER_STYLE", "FLEX_DOCUMENT"):
                simple_response = await _dispatch_simple(intent)
                response = simple_response if simple_response is not None else await first_action(
                    request=request, config=config
                )
            elif intent == "EDIT_DOCUMENT" and not _is_main_workflow_query(q_lower):
                simple_response = await _dispatch_simple("FLEX_DOCUMENT")
                response = simple_response if simple_response is not None else await first_action(
                    request=request, config=config
                )
            elif intent == "EXCEPTION" and _doc_text() and _is_flexible_document_query(q_lower):
                simple_response = await _dispatch_simple("FLEX_DOCUMENT")
                response = simple_response if simple_response is not None else await first_action(
                    request=request, config=config
                )
            else:
                # MAIN_TOPIC/NEGATIVE/EDIT/EXCEPTION → 바로 workflow
                response = await first_action(request=request, config=config)

    elif request.action == "selection_main_topic":
        response = await selection_main_topic(request=request, config=config)

    elif request.action == "selection_negative_topic":
        response = await selection_negative_topic(request=request, config=config)

    elif request.action == "edit_document":
        response = await edit_document(config=config)

    elif request.action == "exception":
        response = await exception(config=config)

    else:
        raise ActionError()

    track_workflow_node(f"action_{request.action}", time.time() - _start)

    # response에서 response_type과 message 추출
    response_type = response.get("response_type", "")
    message = response.get("message")
    response_data = response.get("data", response)
    title = response.get("ai_generated_title")
    return LLMResponse(
        status = response.get("status", "success"),
        response_type = response_type,
        data = response_data,
        message = message,
        title = title
    )
