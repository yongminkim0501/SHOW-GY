from typing import Any, Dict


def _get(data: Any, key: str, default: Any = None) -> Any:
    """data가 dict이거나 객체일 때 안전하게 필드 추출."""
    if data is None:
        return default
    if isinstance(data, dict):
        return data.get(key, default)
    return getattr(data, key, default)


def _ensure_serializable(value: Any) -> Any:
    """JSON 직렬화 가능한 값으로 변환. list/dict는 재귀, 나머지는 그대로 또는 str."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_ensure_serializable(v) for v in value]
    if isinstance(value, dict):
        return {k: _ensure_serializable(v) for k, v in value.items()}
    # BaseMessage 등 객체는 문자열로
    return str(value)

async def llm_response_serialization(response_type: str, data: Any) -> Dict[str, Any]:
    """
    response_type에 따라 data(state/output)를 API 응답용 dict로 직렬화한다.
    data는 dict 또는 state 객체일 수 있으며, final_response 등이 담겨 있다.

    :param response_type: "selection_main_topic" | "selection_negative_sentence" | "negative_selection" | "final_edit" | "exception"
    :param data: 워크플로 노드 출력 또는 state (final_response 등 포함)
    :return: JSON 호환 dict (클라이언트에 그대로 내려줄 수 있는 형태)
    """
    fr = _get(data, "final_response")

    if response_type == "selection_main_topic":
        # 주제문 후보 리스트 [{"key_id", "main_topic_sentence" or "topic", ...}, ...]
        return {
            "final_response": _ensure_serializable(fr) if fr is not None else [],
        }

    if response_type in ("selection_negative_sentence", "negative_selection"):
        # 부정문: final_response가 dict { negative_id_list, negative_sentence_list, negative_sentence_reason, highlighted_html }
        if not isinstance(fr, dict):
            return {
                "final_response": {},
                "negative_id_list": [],
                "negative_id": [],
                "negative_sentence_list": [],
                "negative_sentence_reason": [],
                "highlighted_html": "",
            }
        negative_id = fr.get("negative_id_list") or fr.get("negative_id") or []
        return {
            "final_response": _ensure_serializable(fr),
            "negative_id_list": _ensure_serializable(negative_id),
            "negative_id": _ensure_serializable(negative_id),
            "negative_sentence_list": _ensure_serializable(fr.get("negative_sentence_list") or []),
            "negative_sentence_reason": _ensure_serializable(fr.get("negative_sentence_reason") or []),
            "highlighted_html": _ensure_serializable(fr.get("highlighted_html") or ""),
        }

    if response_type == "final_edit":
        # 최종 편집 결과: HTML 문자열
        html = fr if isinstance(fr, str) else (str(fr) if fr is not None else "")
        return {
            "final_response": html,
        }

        # exception 또는 기타: final_response에 에러 메시지(문자열) 또는 보존된 주제문 등
    err_or_msg = fr
    if err_or_msg is None:
        err_or_msg = _get(data, "err_msg") or _get(data, "exception_final_response") or "예외가 발생했습니다."
    if not isinstance(err_or_msg, (str, type(None))):
        err_or_msg = _ensure_serializable(err_or_msg)
    return {
        "final_response": err_or_msg,
        "exception_final_response": err_or_msg,
    }