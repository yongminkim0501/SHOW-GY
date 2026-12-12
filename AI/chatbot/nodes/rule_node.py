import logging
import re

from chatbot.config.model_router import get_chat_model
from chatbot.langchain_service.tools import *
from chatbot.states.state import LangGraphState

logger = logging.getLogger(__name__)


async def f_word_filter_node(state: LangGraphState):
    query = state.query or ""

    # 1. 하드코딩 욕설 체크
    f_word_flag = f_word_filtering(query=query)

    # 2. 팀장 등록 금칙어 체크 (백엔드에서 전달받은 ban_word_list 기반)
    ban_word_list = state.ban_word_list or []
    ban_flag, detected = ban_word_filtering(query=query, ban_word_list=ban_word_list)

    return {
        "f_word_check": f_word_flag or ban_flag,
        "ban_word_check": ban_flag,
    }


async def first_query_direction_check_node(state: LangGraphState):
    # 기존 세션에서 이미 input_check가 True로 설정된 경우 스킵 (세션 내 대화형 메시지 허용)
    if state.input_check:
        return {}

    query = state.query

    reference_embedding = default_embedding()
    user_query_embedding = get_embedding(query)
    cos_value = get_max_cos_operation(
        user_input_embedding=user_query_embedding,
        reference_embedding=reference_embedding
    )
    threshold_check = compare_threshold(score=cos_value)
    update_data = {
        "input_check": threshold_check
    }
    return update_data


# ============================================================================
# 팀 규칙 — style_intent_node + ban_check_node
# ============================================================================

# 사용자 쿼리에서 "팀장 스타일 적용" 의도를 감지하는 키워드 패턴.
# 명확한 한국어 표현 위주. 변형/오타 대응이 필요하면 향후 작은 LLM 분류기로 교체.
_STYLE_INTENT_PATTERNS = [
    r"팀장\s*님?\s*(의)?\s*스타일",
    r"팀\s*스타일",
    r"리더\s*님?\s*(의)?\s*스타일",
    r"승인자\s*(의)?\s*스타일",
    r"두괄식",
    r"미괄식",
    r"양괄식",
    r"불릿|불렛|bullet",
    r"번호\s*매김",
    r"격식체|반격식|구어체",
    r"단문|중문|장문",
    r"팀\s*규칙",
]


def _detect_style_intent(query: str) -> bool:
    if not query:
        return False
    for pattern in _STYLE_INTENT_PATTERNS:
        if re.search(pattern, query, re.IGNORECASE):
            return True
    return False


# team_rule 코드값 → 자연어 가이드 한 줄. 시스템 프롬프트에 그대로 박힌다.
_PARAGRAPH_LABELS = {
    "front_loaded": "결론을 문장 처음에 배치하는 두괄식으로 작성한다.",
    "back_loaded": "근거를 먼저 제시하고 결론을 끝에 배치하는 미괄식으로 작성한다.",
    "wrapped": "결론을 처음과 끝에 모두 배치하는 양괄식으로 작성한다.",
    "mixed": "단락마다 결론 위치를 자유롭게 배치한다.",
}
_RESPONSE_FORMAT_LABELS = {
    "narrative": "서술형 문단으로 작성한다.",
    "bullet": "불릿 리스트(• ...)로 항목을 정리한다.",
    "numbered": "1., 2., 3. 같은 번호 매김으로 항목을 정리한다.",
}
_FORMALITY_LABELS = {
    "formal": "정중한 격식체('합니다', '됩니다')로 작성한다.",
    "semi_formal": "반격식체('해요', '드려요')로 작성한다.",
    "casual": "구어체(친근한 톤, 가벼운 표현)로 작성한다.",
}
_SENTENCE_LENGTH_LABELS = {
    "short": "짧고 간결한 단문을 사용한다.",
    "medium": "중간 길이 문장을 사용한다.",
    "long": "복합문과 긴 호흡의 장문을 사용한다.",
}


def apply_style_directive(input_text: str, directive: str) -> str:
    """LLM에 들어갈 user input 텍스트 앞에 style_directive를 prepend.

    style_intent_node가 의도를 감지했을 때만 directive가 비어있지 않음.
    각 LLM 호출 노드에서 이 헬퍼를 거쳐 input을 만들면 일관되게 팀장 스타일이 반영된다.
    """
    if not directive:
        return input_text
    return f"{directive}\n\n[사용자 입력]\n{input_text}"


def _build_style_directive(team_rule: dict) -> str:
    if not isinstance(team_rule, dict):
        return ""
    lines = []
    p = team_rule.get("paragraph_structure")
    if p in _PARAGRAPH_LABELS:
        lines.append(f"- {_PARAGRAPH_LABELS[p]}")
    r = team_rule.get("response_format")
    if r in _RESPONSE_FORMAT_LABELS:
        lines.append(f"- {_RESPONSE_FORMAT_LABELS[r]}")
    fmt = team_rule.get("formality_level")
    if fmt in _FORMALITY_LABELS:
        lines.append(f"- {_FORMALITY_LABELS[fmt]}")
    sl = team_rule.get("sentence_length")
    if sl in _SENTENCE_LENGTH_LABELS:
        lines.append(f"- {_SENTENCE_LENGTH_LABELS[sl]}")
    if not lines:
        return ""
    return "팀장이 지정한 작성 규칙을 반드시 따른다:\n" + "\n".join(lines)


async def style_intent_node(state: LangGraphState):
    """사용자 쿼리에 '팀장 스타일' 의도가 있는지 판단하고, 있으면 style_directive 생성.

    감지 안 됐거나 team_rule이 비어있으면 그대로 통과(apply_team_style=False).
    style_directive는 후속 응답 생성 노드의 시스템 프롬프트에 prepend된다.
    """
    if not _detect_style_intent(state.query or ""):
        return {"apply_team_style": False, "style_directive": ""}
    directive = _build_style_directive(state.team_rule or {})
    if not directive:
        return {"apply_team_style": False, "style_directive": ""}
    return {
        "apply_team_style": True,
        "style_directive": directive,
    }


# --- ban_check_node ---------------------------------------------------------

def _mask_ban_words(text: str, ban_words: list) -> tuple[str, list[str]]:
    """ban_words에 포함된 단어를 동일 길이 '*'로 치환. 반환: (마스킹된 텍스트, 매치된 단어 리스트)."""
    if not text or not ban_words:
        return text, []
    matched: list[str] = []
    masked = text
    for word in ban_words:
        if not word:
            continue
        if word in masked:
            matched.append(word)
            masked = masked.replace(word, "*" * len(word))
    return masked, matched


def _extract_response_text(final_response) -> str:
    """final_response가 dict/list/str 등 다양한 타입이라 안전하게 텍스트만 추출."""
    if final_response is None:
        return ""
    if isinstance(final_response, str):
        return final_response
    if isinstance(final_response, dict):
        for key in ("content", "text", "message", "answer"):
            value = final_response.get(key)
            if isinstance(value, str) and value:
                return value
    if isinstance(final_response, list):
        return " ".join(_extract_response_text(item) for item in final_response if item)
    return str(final_response)


async def _check_ban_contexts_with_llm(text: str, ban_contexts: list) -> list[str]:
    """ban_contexts(자연어 패턴)에 응답이 해당하는지 작은 LLM으로 판정.

    LLM 호출 실패 시 빈 리스트 반환 (safe-fail). 시연 안정성을 위해.
    """
    if not text or not ban_contexts:
        return []
    contexts_text = "\n".join(f"- {c}" for c in ban_contexts if c)
    prompt = (
        "다음 응답 텍스트가 아래 금칙 문맥/패턴 중 어느 것에 해당하는지 판정하라.\n\n"
        f"[응답 텍스트]\n\"\"\"{text}\"\"\"\n\n"
        f"[금칙 문맥]\n{contexts_text}\n\n"
        "해당하는 금칙 항목명을 한 줄에 하나씩 출력하라. "
        "어느 것도 해당하지 않으면 'NONE'만 출력하라."
    )
    try:
        llm = get_chat_model("decision", temperature=0.0)
        result = await llm.ainvoke(prompt)
        text_out = result.content if hasattr(result, "content") else str(result)
    except Exception as e:
        logger.warning(f"[ban_check] LLM 문맥 판정 실패: {type(e).__name__}: {e}")
        return []
    if not text_out or "NONE" in text_out.upper():
        return []
    matched: list[str] = []
    for line in text_out.split("\n"):
        cleaned = line.strip().lstrip("-•*").strip()
        if cleaned and "NONE" not in cleaned.upper():
            matched.append(cleaned)
    return matched


async def ban_check_node(state: LangGraphState):
    """최종 응답 생성 후 호출. ban_word 매칭으로 마스킹 + ban_context LLM 판정.

    위반 발견 시:
      - final_response를 마스킹된 텍스트로 교체 (또는 원본 + 경고 부착)
      - ban_violation에 매칭 정보 저장 (admin/디버깅용)
    """
    response_text = _extract_response_text(state.final_response)
    if not response_text:
        return {}

    masked_text, matched_words = _mask_ban_words(response_text, state.ban_word_list or [])

    ban_contexts = state.ban_context
    if not isinstance(ban_contexts, list):
        ban_contexts = []
    matched_contexts = await _check_ban_contexts_with_llm(masked_text, ban_contexts)

    if not matched_words and not matched_contexts:
        return {}  # 위반 없음 — 통과

    violation = {
        "matched_words": matched_words,
        "matched_contexts": matched_contexts,
    }

    # 컨텍스트 위반이면 응답 끝에 경고 부착 (마스킹만으로는 부족하니).
    final_text = masked_text
    if matched_contexts:
        final_text += (
            "\n\n[알림] 본 응답은 팀장이 지정한 금칙 문맥에 일부 해당하여 조정되었습니다."
        )

    # final_response 원본 형태 유지하면서 텍스트만 교체.
    if isinstance(state.final_response, dict):
        new_response = dict(state.final_response)
        replaced = False
        for key in ("content", "text", "message", "answer"):
            if key in new_response and isinstance(new_response[key], str):
                new_response[key] = final_text
                replaced = True
                break
        if not replaced:
            new_response["content"] = final_text
    else:
        new_response = final_text

    return {
        "final_response": new_response,
        "ban_violation": violation,
    }
