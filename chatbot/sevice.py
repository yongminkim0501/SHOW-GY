import re
import logging
from typing import Any, Dict, Tuple

from langchain_core.messages import HumanMessage, AIMessage, BaseMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from core.exceptions import ActionError

logger = logging.getLogger(__name__)
from schemas.schema import ChatRequest, LLMResponse
from chatbot.config.model_router import get_chat_model
from chatbot.workflows.unified_workflow import app as langgraph_app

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

대화 맥락 사용:
- 이전 대화가 있으면 사용자가 일관되게 유지하려는 톤/스타일/포맷을 파악해서 동일하게 적용합니다.
- 단, 출력은 여전히 "문장 텍스트"만 — 이전 대화를 인용하거나 설명하지 않습니다.
""",
    ),
    MessagesPlaceholder("history", optional=True),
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
    history: list[BaseMessage] | None = None,
) -> str:
    if intent == "delete":
        return ""
    if intent in {"rewrite", "summarize", "tone_change"} and not selected_text.strip():
        return ""

    # 슬라이딩 윈도우 적용. simple_handlers의 헬퍼를 재사용해 정책 일관성 유지.
    from chatbot.handlers.simple_handlers import slice_recent_messages
    history_slice = slice_recent_messages(history)

    try:
        chain = delta_edit_prompt | get_chat_model("editor_delta")
        response = await chain.ainvoke(
            {
                "intent": intent,
                "user_request": user_request,
                "before_text": before_text,
                "selected_text": selected_text,
                "after_text": after_text,
                "history": history_slice,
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


async def handle_editor_delta_request(
    request: ChatRequest,
    history: list[BaseMessage] | None = None,
) -> Dict[str, Any]:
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
        history=history,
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
    # thread_id 가 있으면 LangGraph state.messages 에서 최근 대화 가져와서 스타일 일관성에 활용.
    # 없으면 history=[] 로 폴백 — 기존 동작과 동일.
    history: list[BaseMessage] = []
    thread_id = getattr(request, "thread_id", None)
    if thread_id:
        config = {"configurable": {"thread_id": thread_id}}
        history = await _get_prior_messages(config)
    return await handle_editor_delta_request(request, history=history)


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
        "approver_id": getattr(request, "approver_id", None) or "",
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

async def _get_prior_messages(config: dict) -> list[BaseMessage]:
    """LangGraph state 에서 messages 추출. 세션 없거나 실패하면 빈 리스트.

    Simple handler 경로는 LangGraph 를 거치지 않으므로 직접 state 스냅샷을 읽어 history 로 활용.
    """
    try:
        snapshot = await langgraph_app.aget_state(config)
        values = snapshot.values if snapshot and hasattr(snapshot, "values") else None
        if isinstance(values, dict):
            msgs = values.get("messages") or []
            if isinstance(msgs, list):
                return msgs
    except Exception as e:
        logger.warning(f"_get_prior_messages 실패 (history=[] 로 폴백): {e}")
    return []


async def _append_simple_history(config: dict, user_text: str, ai_text: str) -> None:
    """Simple handler 응답을 LangGraph state.messages 에 누적.

    LangGraphState.messages 에는 add_messages reducer 가 붙어 있어 update_state 로 넘기면 자동 append.
    workflow 를 안 거치는 simple handler 경로의 대화도 다음 턴 history 로 이어지게 만든다.

    LangGraph 가 'aupdate_state' 호출 시 그래프의 어느 노드 위치에서 업데이트하는지 모르면
    'Ambiguous update, specify as_node' 로 거절한다. as_node 를 명시해야 한다.
    - 빈 thread: 가상의 '__start__' 위치에서 update (entry 직후로 인식됨)
    - 기존 thread: 마지막으로 실행된 노드 이름을 그대로 사용
    """
    if not user_text and not ai_text:
        return
    to_append: list[BaseMessage] = []
    if user_text:
        to_append.append(HumanMessage(content=user_text))
    if ai_text:
        to_append.append(AIMessage(content=ai_text))
    if not to_append:
        return

    # 현재 thread state 의 마지막 실행 노드를 찾아 as_node 로 넘긴다.
    as_node = "__start__"
    try:
        snap = await langgraph_app.aget_state(config)
        # snapshot.next 가 다음 실행 예정 노드 튜플. 그 직전 노드를 추정해야 하지만,
        # 단순화를 위해 metadata.step 기반 or '__start__' 폴백을 사용.
        # langgraph 0.x: snap 에 'metadata' 와 'config' 가 있다. 가장 단순한 방법은
        # next 가 비어 있고 values 가 비어 있으면 새 thread → '__start__'.
        # 그 외는 reducer 만 트리거하면 되므로 임의 노드명도 동작한다.
        snap_values = getattr(snap, "values", None) if snap else None
        if isinstance(snap_values, dict) and snap_values:
            # 기존 thread 가 있으면 add_messages reducer 만 트리거되면 충분.
            # 'simple_handler_turn' 은 그래프에 없지만 langgraph 는 unknown 노드명도
            # state update 용으로 받아들인다 (channels 만 갱신).
            as_node = "simple_handler_turn"
    except Exception:
        pass

    try:
        await langgraph_app.aupdate_state(config, {"messages": to_append}, as_node=as_node)
    except Exception as e:
        logger.warning(f"_append_simple_history 실패 (계속 진행) as_node={as_node}: {e}")


def _extract_ai_text_for_history(simple_response: dict | None) -> str:
    """Simple handler 결과 dict 에서 history 에 적을 AI 텍스트 추출.

    final_response 가 문자열인 경우만 누적. dict/list (apply_leader_style 등) 는 1단계 범위 밖.
    """
    if not simple_response:
        return ""
    data = simple_response.get("data") or {}
    final = data.get("final_response")
    if isinstance(final, str):
        return final
    return ""


async def chatbot_request(db, redis_client, request: ChatRequest):
    import time
    from chatbot.metrics import track_action, track_workflow_node
    from chatbot.handlers.simple_handlers import extract_text_from_delta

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

    # 사용자 입력을 통합 그래프에 그대로 던진다. 라우팅은 그래프 안의 dispatcher_agent 가 결정.
    document_text = extract_text_from_delta(request.delta_document) or (request.document or "")

    # 사용자 선택 도구(generate_topics/find_negatives/edit_negatives) 가 sub_graph 안에서 활용하는
    # html_list (문서 트리 구조). delta_document 가 있으면 그걸 변환, 없으면 json_document, 둘 다 없으면 빈 리스트.
    if request.delta_document:
        html_list = _delta_to_sentence_tree(request.delta_document)
    elif request.json_document:
        html_list = request.json_document
    else:
        html_list = []

    initial_state = {
        "query": request.query or "",
        "document": document_text,
        "html_list": html_list,
        "messages": [HumanMessage(content=request.query or "")],
        "action": request.action,
        "response_type": "",
        "final_response": None,
        "selected_topic_id": getattr(request, "selected_topic_id", "") or "",
        "selected_negative_id": getattr(request, "selected_negative_id", "") or "",
        "style_profile": getattr(request, "style_profile", None) or "",
        "ban_word_list": getattr(request, "ban_word_list", None) or [],
        "ban_context": getattr(request, "ban_context", None),
        "team_rule": getattr(request, "team_rule", None) or {},
        "approver_id": getattr(request, "approver_id", None) or "",
        "dispatcher_iterations": 0,
        # 챗봇 입력창에 첨부한 참고 문서 텍스트 (이미 backend 가 추출 완료)
        "input_docs": getattr(request, "input_docs", None) or "",
        "input_docs_check": bool(getattr(request, "input_docs", None)),
        "input_docs_kind": getattr(request, "input_docs_kind", None) or "",
        # 양식 정보 보존용 — Quill 에디터의 raw HTML (헤딩/리스트 attribute 포함). undo/diff 백업에 사용.
        "document_raw": getattr(request, "document", None) or "",
    }
    final_state = await langgraph_app.ainvoke(initial_state, config=config)

    track_workflow_node(f"action_{request.action}", time.time() - _start)

    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state

    return LLMResponse(
        status="success",
        response_type=response_type,
        data=state_data,
        message=None,
        title=state_data.get("ai_generated_title") if isinstance(state_data, dict) else None,
    )


async def chatbot_request_stream(db, redis_client, request: ChatRequest):
    """SSE 스트림 모드 — dispatcher_agent 노드의 LLM 토큰을 단위로 yield + final state 마지막.

    프론트엔드 UX: "생각 중..." 대신 토큰 단위로 메시지가 채워지는 ChatGPT/Claude 형태.

    yield 형식:
      {"type": "token", "text": "안"}              ← dispatcher LLM 토큰
      {"type": "tool",  "name": "apply_last_..."}  ← 도구 호출 시작 (UX 표시용)
      {"type": "final", "response_type": "...", "data": {...}}  ← 최종 state
    """
    import time
    from chatbot.metrics import track_action, track_workflow_node
    from chatbot.handlers.simple_handlers import extract_text_from_delta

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

    document_text = extract_text_from_delta(request.delta_document) or (request.document or "")
    if request.delta_document:
        html_list = _delta_to_sentence_tree(request.delta_document)
    elif request.json_document:
        html_list = request.json_document
    else:
        html_list = []

    initial_state = {
        "query": request.query or "",
        "document": document_text,
        "html_list": html_list,
        "messages": [HumanMessage(content=request.query or "")],
        "action": request.action,
        "response_type": "",
        "final_response": None,
        "selected_topic_id": getattr(request, "selected_topic_id", "") or "",
        "selected_negative_id": getattr(request, "selected_negative_id", "") or "",
        "style_profile": getattr(request, "style_profile", None) or "",
        "ban_word_list": getattr(request, "ban_word_list", None) or [],
        "ban_context": getattr(request, "ban_context", None),
        "team_rule": getattr(request, "team_rule", None) or {},
        "approver_id": getattr(request, "approver_id", None) or "",
        "dispatcher_iterations": 0,
        "input_docs": getattr(request, "input_docs", None) or "",
        "input_docs_check": bool(getattr(request, "input_docs", None)),
        "input_docs_kind": getattr(request, "input_docs_kind", None) or "",
        # 양식 정보 보존용 — Quill 에디터의 raw HTML (헤딩/리스트 attribute 포함). undo/diff 백업에 사용.
        "document_raw": getattr(request, "document", None) or "",
    }

    final_state_values = None

    # 사용자에게 노출할 LangGraph 노드 화이트리스트.
    # astream_events 는 내부 runnable 까지 모두 발화하므로 노드명으로 필터.
    EXPOSED_NODES = {
        "filtering",          # 금칙어 입력 필터
        "domain_guard",       # 도메인/주제 가드
        "style_intent",       # 팀장 스타일 의도 감지
        "plan",               # 사용자 의도 분석 + 처리 계획
        "tool_node",          # 도구 실행 컨테이너 (개별 도구는 on_tool_start 로 별도 노출)
        "unified_response_node",  # 응답 종합
        "ban_check",          # 금칙어 후처리
    }
    started_steps: dict[str, float] = {}  # key → start_time (elapsed_ms 계산용)

    def _emit_step_done(key: str):
        """start_time 이 기록된 step 의 elapsed_ms 계산해 done 이벤트 생성."""
        start_t = started_steps.get(key)
        if start_t is None:
            return {"type": "step", "key": key, "state": "done"}
        elapsed_ms = int((time.time() - start_t) * 1000)
        return {"type": "step", "key": key, "state": "done", "elapsed_ms": elapsed_ms}

    try:
        async for event in langgraph_app.astream_events(initial_state, config=config, version="v2"):
            kind = event.get("event")
            ev_name = event.get("name", "") or ""

            # dispatcher_agent 노드의 LLM 토큰만 사용자에게 stream
            if kind == "on_chat_model_stream":
                node = (event.get("metadata") or {}).get("langgraph_node", "")
                if node != "dispatcher_agent":
                    continue
                chunk = (event.get("data") or {}).get("chunk")
                content = getattr(chunk, "content", None) if chunk else None
                # content 는 모델/streaming 모드에 따라 다양한 형태:
                #  - str (ChatOpenAI, ChatGoogleGenerativeAI 일반)
                #  - list[dict] (Anthropic bind_tools 시 — [{"type":"text","text":"..."}])
                #  - list[str] (드물게)
                text_out = ""
                if isinstance(content, str):
                    text_out = content
                elif isinstance(content, list):
                    parts = []
                    for blk in content:
                        if isinstance(blk, dict):
                            t = blk.get("type")
                            if t == "text" and isinstance(blk.get("text"), str):
                                parts.append(blk["text"])
                        elif isinstance(blk, str):
                            parts.append(blk)
                    text_out = "".join(parts)
                if text_out:
                    yield {"type": "token", "text": text_out}

            # LangGraph 노드 진입/종료 → step 카드 (elapsed_ms 포함)
            elif kind == "on_chain_start" and ev_name in EXPOSED_NODES:
                if ev_name not in started_steps:
                    started_steps[ev_name] = time.time()
                    yield {"type": "step", "key": ev_name, "state": "start"}
            elif kind == "on_chain_end" and ev_name in EXPOSED_NODES:
                yield _emit_step_done(ev_name)

            # dispatcher_agent 진입/종료 도 동일 인터페이스로 (LLM 생각 단계 표시용)
            elif kind == "on_chain_start" and ev_name == "dispatcher_agent":
                if ev_name not in started_steps:
                    started_steps[ev_name] = time.time()
                    yield {"type": "step", "key": "dispatcher_agent", "state": "start"}
            elif kind == "on_chain_end" and ev_name == "dispatcher_agent":
                yield _emit_step_done("dispatcher_agent")

            # 도구 호출 시작/종료 — UX 표시용 (도구명을 그대로 key 로)
            elif kind == "on_tool_start":
                tool_name = ev_name
                if tool_name:
                    started_steps[tool_name] = time.time()
                    yield {"type": "step", "key": tool_name, "state": "start"}
                    # 레거시 호환 (frontend 가 type='tool' 도 받음)
                    yield {"type": "tool", "name": tool_name}
            elif kind == "on_tool_end":
                tool_name = ev_name
                if tool_name:
                    yield _emit_step_done(tool_name)
    except Exception as e:
        logger.error(f"[stream] astream_events 실패: {e}")
        yield {"type": "error", "message": str(e)}

    # 최종 state 가져오기 (체크포인트에서)
    try:
        snap = await langgraph_app.aget_state(config)
        final_state_values = snap.values if snap else None
    except Exception as e:
        logger.warning(f"[stream] aget_state 실패: {e}")

    track_workflow_node(f"action_{request.action}_stream", time.time() - _start)

    if isinstance(final_state_values, dict):
        response_type = final_state_values.get("response_type", "general_chat") or "general_chat"
        # LangChain Message 객체(HumanMessage/AIMessage/ToolMessage)는 JSON 직렬화 안 됨 → frontend 가 쓸 일 없는 키 제거
        state_data = {
            k: v for k, v in final_state_values.items()
            if k not in ("messages", "ban_context")  # ban_context 도 pydantic 객체일 수 있음
        }
    else:
        response_type = "general_chat"
        state_data = {}

    yield {
        "type": "final",
        "response_type": response_type,
        "data": state_data,
        "title": state_data.get("ai_generated_title") if isinstance(state_data, dict) else None,
    }
