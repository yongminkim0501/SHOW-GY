import logging

logger = logging.getLogger(__name__)

from langchain_core.runnables import RunnableConfig
from chatbot.states.state import LangGraphState, ExceptionState, NegativeState
from chatbot.langchain_service.repos.redis_common_repo import render_html_with_highlights


async def transform_to_sub(state: LangGraphState) -> dict:
    # 메인 State에서 서브 그래프에 필요한 데이터만 추출해서 dict로 반환
    raw_input_docs = (state.input_docs or state.document or "").strip()
    input_docs = []
    if raw_input_docs:
        input_docs.append({
            "content": raw_input_docs,
            "source": "request.document",
        })

    return {
        "query": state.query,
        "redis_original_id": state.redis_original_key,
        "input_docs": input_docs,
        "input_docs_check": bool(input_docs),
        "style_directive": getattr(state, "style_directive", "") or "",
    }

# 2. 서브 State -> 메인 State 변환 함수
async def transform_from_sub(state: dict) -> dict:
    # 서브 그래프의 최종 결과물 중 메인 State에 저장할 것만 추출
    if isinstance(state, dict):
        # state.get() 대신 안전한 접근 또는 dict direct access
        final_data = state.get("final_response")
        ref_sources = state.get("reference_sources") or []
    else:
        final_data = getattr(state, "final_response", None)
        ref_sources = getattr(state, "reference_sources", None) or []

    return {
        "response_type": "selection_main_topic",
        "final_response": final_data,
        "reference_sources": ref_sources,
    }

def _get(state, key: str, default=None):
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


async def transform_main_to_negative(state: LangGraphState) -> dict:
    redis_original_key = _get(state, "redis_original_key", "") or ""
    main_topic = _get(state, "main_topic", "") or ""

    # 주제문 선택 후: selected_topic_id로 final_response(주제문 리스트)에서 선택된 주제문 텍스트 추출
    sid = _get(state, "selected_topic_id", "") or ""
    fr = _get(state, "final_response")
    logger.debug(f"[부정문] transform_main_to_negative: redis_original_key={redis_original_key!r}, main_topic(초기)={main_topic[:80]!r}..., selected_topic_id={sid!r}, final_response type={type(fr).__name__}, len={len(fr) if isinstance(fr, (list, dict)) else 'N/A'}")
    if not main_topic:
        if isinstance(fr, list) and sid:
            for i, item in enumerate(fr):
                if isinstance(item, dict):
                    kid = item.get("key_id")
                    logger.debug(f"[부정문]   final_response[{i}] key_id={kid!r}, match={kid == sid}")
                    if kid == sid:
                        main_topic = item.get("main_topic_sentence") or item.get("topic") or ""
                        logger.debug(f"[부정문]   매칭됨 → main_topic={main_topic[:80]!r}...")
                        break
        else:
            logger.debug(f"[부정문]   main_topic 미설정: fr is list={isinstance(fr, list)}, sid 비어있음={not sid}")

    return {
        "main_topic": main_topic,
        "redis_original_id": redis_original_key
    }

async def transform_main_from_negative(state: NegativeState, config: RunnableConfig) -> dict:
    """
    부정문 선정 결과를 메인 그래프로 전달.
    빨간 밑줄이 적용된 HTML을 함께 반환.
    """
    redis_client = config["configurable"].get("redis_client")
    
    # state에서 데이터 추출
    if isinstance(state, dict):
        final_data = state.get("final_response")
        redis_key = state.get("redis_original_id", "")
    else:
        final_data = getattr(state, "final_response", None)
        redis_key = getattr(state, "redis_original_id", "")
    
    # 부정문 인덱스 추출
    negative_indices = []
    if isinstance(final_data, dict):
        id_list = final_data.get("negative_id_list") or final_data.get("negative_id") or []
        # id가 문자열일 수 있으므로 int로 변환
        for idx in id_list:
            try:
                negative_indices.append(int(idx))
            except (ValueError, TypeError):
                pass
    
    # 빨간 밑줄이 적용된 HTML 생성
    highlighted_html = ""
    if redis_client and redis_key and negative_indices:
        try:
            highlighted_html = await render_html_with_highlights(
                redis_key=redis_key,
                redis_client=redis_client,
                negative_indices=negative_indices,
                edits=None  # 부정문 선정 단계에서는 편집 없음
            )
            logger.debug(f"[부정문] highlighted_html 생성 완료: 길이={len(highlighted_html)}, 부정문 인덱스={negative_indices}")
        except Exception as e:
            logger.debug(f"[부정문] highlighted_html 생성 실패: {e}")
    
    # final_data에 highlighted_html 추가
    if isinstance(final_data, dict):
        final_data["highlighted_html"] = highlighted_html
    else:
        final_data = {
            "negative_id_list": negative_indices,
            "negative_sentence_list": [],
            "negative_sentence_reason": [],
            "highlighted_html": highlighted_html
        }
    
    return {
        "response_type": "selection_negative_sentence",
        "final_response": final_data
    }

'''
---------------------------------------------------------
'''

async def transform_negative_to_edit(state: LangGraphState) -> dict:
    # 1. 원본 데이터 확보 (메인 State)
    original_key = state.redis_original_key
    selected_negative_id = _get(state, "selected_negative_id", "") or ""
    # final_response: 부정문 노드는 negative_id_list, negative_sentence_list(문자열 리스트), negative_sentence_reason 반환
    # EditState.negative_sentence_list는 list[dict] 기대 → 여기서 변환
    negative_sentences: list = []
    if isinstance(state.final_response, dict):
        fr = state.final_response
        ids = fr.get("negative_id_list") or fr.get("negative_id") or []
        sentences = fr.get("negative_sentence_list", [])
        reasons = fr.get("negative_sentence_reason") or []
        if isinstance(sentences, list):
            for i in range(len(sentences)):
                s = sentences[i]
                item = (
                    s
                    if isinstance(s, dict)
                    else {
                        "id": ids[i] if i < len(ids) else "",
                        "sentence": s,
                        "reason": reasons[i] if i < len(reasons) else "",
                    }
                )
                negative_sentences.append(item)
        elif isinstance(sentences, dict):
            negative_sentences = [sentences] if sentences else []

    # 사용자가 선택한 부정문이 있다면 편집 대상을 해당 문장(들)으로 좁힌다.
    # selected_negative_id는 단일("3") 또는 다중("1,3,5") 쉼표 구분 문자열을 모두 지원.
    if selected_negative_id:
        selected_set = {s.strip() for s in str(selected_negative_id).split(",") if s.strip()}
        filtered_negative_sentences = [
            item
            for item in negative_sentences
            if str(item.get("id", "")) in selected_set
        ]
        if filtered_negative_sentences:
            negative_sentences = filtered_negative_sentences

    # 2. 서브 그래프 규격(EditState)에 맞춰 매핑
    use_internal_llm = len(negative_sentences) == 0
    mapping_result = {
        "redis_original_key": original_key,
        "negative_sentence_list": negative_sentences,
        "style_profile": _get(state, "style_profile", "") or "",
        "style_directive": _get(state, "style_directive", "") or "",
        "use_internal_llm": use_internal_llm,
        "fallback_reason": "negative_sentence_list_missing_or_empty" if use_internal_llm else "",
    }
    return mapping_result

async def transform_main_from_edit(state: dict) -> dict:
    # 서브 그래프 결과(state)에서 편집된 응답 추출
    final_edit = state.get("final_edit_response") if isinstance(state, dict) else getattr(state, "final_edit_response", None)
    removed = state.get("removed_sentences") if isinstance(state, dict) else getattr(state, "removed_sentences", [])
    logger.debug(f"[편집] transform_from_edit: final_edit_response type={type(final_edit).__name__}, removed_sentences={len(removed) if removed else 0}개")
    update_data = {
        "response_type": "final_edit",
        "final_response": final_edit,
        "removed_sentences": removed or [],
    }
    return update_data

async def transform_main_to_exception(state: LangGraphState) -> dict:
    html_list = _get(state, "html_list", [])
    if not isinstance(html_list, list):
        html_list = []

    update_data = {
        "f_word_check": _get(state, "f_word_check", False),
        "input_check": _get(state, "input_check", False),
        "exception_query": _get(state, "query", "") or "",
        "previous_action": _get(state, "action", "") or "",
        "style_profile": _get(state, "style_profile", "") or "",
        "html_list": html_list,
    }
    return update_data

async def transform_main_from_exception(state: dict) -> dict:
    # 서브 그래프 결과에서 err_msg 추출
    if isinstance(state, dict):
        err_msg = state.get("err_msg", "예외가 발생했습니다.")
        # 주제문 데이터가 보존되었는지 확인
        preserved_final_response = state.get("preserved_final_response")
        has_topics = state.get("has_topics", False)
        style_profile = state.get("style_profile", "") or ""
    else:
        err_msg = getattr(state, "err_msg", "예외가 발생했습니다.")
        preserved_final_response = getattr(state, "preserved_final_response", None)
        has_topics = getattr(state, "has_topics", False)
        style_profile = getattr(state, "style_profile", "") or ""
    
    # 주제문이 있으면 주제문을 우선 표시
    if has_topics and preserved_final_response:
        update_data = {
            "final_response": preserved_final_response,
            "response_type": "selection_main_topic",  # 주제문이 있으면 주제문으로 표시
            "style_profile": style_profile,
        }
    else:
        update_data = {
            "final_response": err_msg,
            "response_type": "exception",
            "style_profile": style_profile,
        }
    return update_data
