# nodes/sub_edit_node.py
from langchain_core.runnables import RunnableConfig

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_edit_workflow import edit_sub_graph  # 서브 그래프 임포트
from chatbot.workflows.sub_exception_workflow import exception_sub_graph

'''async def call_edit_sub_graph_node(state: LangGraphState, config:RunnableConfig):
    """메인 State에서 서브 그래프용 입력을 생성하고 호출하는 래퍼 노드"""
    print(f"--- [DEBUG] 래퍼 함수 내부 state.redis_original_key: '{state.redis_original_key}'")
    # 1. 명시적 매핑 (Flattening)
    sub_input = {
        "redis_original_key": state.redis_original_key,
        "negative_sentence_list": state.final_response.get("negative_sentence_list", []),
        "final_response": state.final_response
    }

    print(f"--- [DEBUG] 서브 그래프 진입 전 데이터 매핑: {sub_input}")

    # 2. 서브 그래프 실행
    # 서브 그래프가 리턴하는 결과는 메인 그래프의 State로 병합됩니다.
    return await edit_sub_graph.ainvoke(sub_input, config = config)'''

'''
async def call_edit_sub_graph_node(state: LangGraphState, config: RunnableConfig):
    sub_input = {
        "redis_original_key": state.redis_original_key,
        "negative_sentence_list": state.final_response.get("negative_sentence_list", []),
        "final_response": state.final_response
    }

    # 1. 서브 그래프 실행 결과를 변수에 담습니다.
    sub_result = await edit_sub_graph.ainvoke(sub_input, config=config)

    # 2. 메인 그래프의 State 규격(final_edit_response)에 맞춰서 리턴합니다.
    # 서브 그래프가 내뱉은 'edit_document_list'를 'final_edit_response'에 매핑합니다.
    return {
        "final_edit_response": sub_result.get("edit_document_list", [])
    }'''


# nodes/sub_edit_node.py

def _negative_sentence_list_to_dicts(final_response) -> list:
    """부정문 노드 반환값(문자열 리스트)을 EditState용 list[dict]로 변환."""
    if not isinstance(final_response, dict):
        return []
    ids = final_response.get("negative_id_list") or final_response.get("negative_id") or []
    sentences = final_response.get("negative_sentence_list", [])
    reasons = final_response.get("negative_sentence_reason") or []
    if not isinstance(sentences, list):
        return []
    result = []
    for i in range(len(sentences)):
        s = sentences[i]
        result.append(
            s
            if isinstance(s, dict)
            else {
                "id": ids[i] if i < len(ids) else "",
                "sentence": s,
                "reason": reasons[i] if i < len(reasons) else "",
            }
        )
    return result


async def call_edit_sub_graph_node(state: LangGraphState, config: RunnableConfig):
    def _safe_get(src, key, default=None):
        if isinstance(src, dict):
            return src.get(key, default)
        return getattr(src, key, default)

    # 1. 서브 그래프 입력: transform_to_edit 결과를 우선 사용하고, 없으면 final_response에서 복구
    top_level_negative_list = _safe_get(state, "negative_sentence_list", [])
    raw_list = top_level_negative_list
    if not raw_list:
        fr = _safe_get(state, "final_response", None)
        raw_list = fr.get("negative_sentence_list", []) if isinstance(fr, dict) else []

    negative_sentence_list = (
        raw_list
        if raw_list and isinstance(raw_list[0], dict)
        else _negative_sentence_list_to_dicts(_safe_get(state, "final_response", {}) or {})
    )

    use_internal_llm = bool(_safe_get(state, "use_internal_llm", False)) or len(negative_sentence_list) == 0

    sub_input = {
        "redis_original_key": _safe_get(state, "redis_original_key", "") or "",
        "negative_sentence_list": negative_sentence_list,
        "style_profile": _safe_get(state, "style_profile", "") or "",
        "use_internal_llm": use_internal_llm,
        "fallback_reason": (
            _safe_get(state, "fallback_reason", "") or "negative_sentence_list_missing_or_empty"
        ) if use_internal_llm else "",
        "final_response": _safe_get(state, "final_response", None),
    }

    # 2. 서브 그래프 실행
    sub_result = await edit_sub_graph.ainvoke(sub_input, config=config)

    # 3. 데이터 추출 (방어적으로 작성)
    if isinstance(sub_result, dict):
        actual_data = sub_result.get("final_edit_response", [])
        removed = sub_result.get("removed_sentences", [])
    else:
        actual_data = getattr(sub_result, "final_edit_response", [])
        removed = getattr(sub_result, "removed_sentences", [])

    print(f"--- [CHECK] 서브 그래프에서 꺼낸 순수 데이터: {actual_data}, removed_sentences: {len(removed)}개")

    # 4. 메인 State 업데이트
    return {
        "final_edit_response": actual_data,
        "removed_sentences": removed,
    }

async def call_exception_sub_graph_node(state: LangGraphState, config: RunnableConfig):
    sub_input = {
        "f_word_check": state.f_word_check,
        "input_check": state.input_check,
        "exception_query": state.query,
        "style_profile": getattr(state, "style_profile", "") if not isinstance(state, dict) else state.get("style_profile", ""),
        "html_list": getattr(state, "html_list", []) if not isinstance(state, dict) else state.get("html_list", []),
    }
    sub_result = await exception_sub_graph.ainvoke(sub_input, config = config)
    
    # 서브 그래프 결과에서 err_msg 추출
    if isinstance(sub_result, dict):
        err_msg = sub_result.get("err_msg", "예외가 발생했습니다.")
    else:
        err_msg = getattr(sub_result, "err_msg", "예외가 발생했습니다.")

    # 주제문 데이터 보존: final_response가 리스트(주제문)인 경우 보존
    preserved_final_response = None
    if isinstance(state.final_response, list) and len(state.final_response) > 0:
        # 주제문 데이터 구조 확인
        if isinstance(state.final_response[0], dict):
            if "main_topic_sentence" in state.final_response[0] or "topic" in state.final_response[0]:
                preserved_final_response = state.final_response

    style_profile = (
        sub_result.get("style_profile", "") if isinstance(sub_result, dict)
        else getattr(sub_result, "style_profile", "")
    )

    result = {
        "err_msg": err_msg,
        "style_profile": style_profile or "",
    }
    
    # 주제문이 있으면 보존
    if preserved_final_response:
        result["preserved_final_response"] = preserved_final_response
        result["has_topics"] = True
    
    return result
