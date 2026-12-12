"""
chatbot_service.serialize_llm_data 테스트 (static method)
- final_edit에서 removed_sentences / edited_sentences 전달 검증
- negative_selection 직렬화 검증
- edge: 빈 데이터, None 값, 혼합 타입
"""
import pytest
from service.chatbot.chatbot_service import ChatBotService

serialize = ChatBotService.serialize_llm_data


# --- final_edit: removed_sentences 전달 ---

async def test_final_edit_with_removed_sentences():
    data = {
        "final_response": "<p>수정된 문서</p>",
        "removed_sentences": ["삭제된 문장1", "삭제된 문장2"],
        "edited_sentences": [],
    }
    result = await serialize("final_edit", data)

    assert len(result["removed_sentences"]) == 2
    assert result["removed_sentences"][0] == "삭제된 문장1"
    assert result["edited_sentences"] == []
    assert "ops" in result["final_response"]


async def test_final_edit_with_edited_sentences():
    data = {
        "final_response": {"ops": [{"insert": "수정본\n"}]},
        "removed_sentences": [],
        "edited_sentences": [{"sentence_idx": 0, "edited_sentence": "수정된 문장"}],
    }
    result = await serialize("final_edit", data)

    assert result["removed_sentences"] == []
    assert len(result["edited_sentences"]) == 1
    assert result["final_response"]["ops"][0]["insert"] == "수정본\n"


async def test_final_edit_with_both():
    data = {
        "final_response": "<p>결과</p>",
        "removed_sentences": ["제거할 문장"],
        "edited_sentences": [{"sentence_idx": 2, "edited_sentence": "대체 문장"}],
    }
    result = await serialize("final_edit", data)

    assert len(result["removed_sentences"]) == 1
    assert len(result["edited_sentences"]) == 1


async def test_final_edit_no_surgical_data():
    """removed/edited 없이 HTML만 오는 경우 (기존 호환)"""
    data = {"final_response": "<p>기존 방식</p>"}
    result = await serialize("final_edit", data)

    assert result["removed_sentences"] == []
    assert result["edited_sentences"] == []
    assert "ops" in result["final_response"]


async def test_final_edit_delta_passthrough():
    delta = {"ops": [{"insert": "직접 Delta\n"}]}
    data = {"final_response": delta}
    result = await serialize("final_edit", data)

    assert result["final_response"]["ops"][0]["insert"] == "직접 Delta\n"


async def test_final_edit_empty_html():
    data = {"final_response": ""}
    result = await serialize("final_edit", data)
    assert result["final_response"] == {"ops": []}


# --- negative_selection ---

async def test_negative_selection_full():
    data = {
        "final_response": {
            "negative_sentence_list": ["문장1", "문장2"],
            "negative_id_list": [1, 3],
            "negative_sentence_reason": ["이유1", "이유2"],
            "highlighted_delta": {"ops": [{"insert": "문장1", "attributes": {"underline": True}}]},
        }
    }
    result = await serialize("negative_selection", data)

    assert len(result["negative_sentence_list"]) == 2
    assert result["negative_id_list"] == [1, 3]
    assert "ops" in result["highlighted_delta"]


async def test_negative_selection_empty():
    data = {"final_response": {}}
    result = await serialize("negative_selection", data)
    assert result["negative_sentence_list"] == []
    assert result["negative_id_list"] == []


async def test_negative_selection_html_fallback():
    data = {
        "final_response": {
            "negative_sentence_list": ["문장"],
            "negative_id_list": [1],
            "highlighted_html": "<p><u>문장</u></p>",
        }
    }
    result = await serialize("negative_selection", data)
    assert "ops" in result["highlighted_delta"]


# --- other types ---

async def test_selection_main_topic():
    data = {"final_response": [{"key_id": "abc", "main_topic_sentence": "주제1"}]}
    result = await serialize("selection_main_topic", data)
    assert len(result["final_response"]) == 1


async def test_exception_data():
    data = {"final_response": "에러 메시지"}
    result = await serialize("exception", data)
    assert result["final_response"] == "에러 메시지"


# --- edge cases ---

async def test_serialize_none_data():
    result = await serialize("final_edit", None)
    assert "final_response" in result


async def test_serialize_unknown_type():
    data = {"final_response": "알 수 없는 타입"}
    result = await serialize("unknown_type", data)
    assert result["final_response"] is not None
