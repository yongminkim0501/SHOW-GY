from unittest.mock import AsyncMock

import pytest

from chatbot.nodes import node as response_node_module
from chatbot.nodes import sub_edit_node as edit_module
from chatbot.nodes import sub_negative_selection_node as negative_selection_module
from chatbot.states.state import NegativeState


class TestWorkflowSmoke:
    @pytest.mark.asyncio
    async def test_negative_selection_preserves_reasons_and_normalizes_output(self, monkeypatch):
        original_document_list = [
            "첫 번째 문장",
            "핵심과 무관한 문장",
            "세 번째 문장",
        ]

        async def fake_get_document_as_sentence_list(redis_key, redis_client):
            return original_document_list

        async def fake_check_document_by_main_topic(main_topic, original_document):
            return {
                "negative_id": ["1", "99", ""],
                "negative_sentence": [
                    "모델이 잘못 복사한 문장",
                    "없는 문장",
                    "세 번째 문장",
                ],
                "negative_reason": [
                    "주제와 무관한 문장",
                    "잘못된 인덱스",
                    "문장 매칭으로 복구",
                ],
            }

        monkeypatch.setattr(
            negative_selection_module,
            "get_document_as_sentence_list",
            fake_get_document_as_sentence_list,
        )
        monkeypatch.setattr(
            negative_selection_module,
            "check_document_by_main_topic",
            fake_check_document_by_main_topic,
        )

        state = NegativeState(
            redis_original_id="doc:test-thread",
            main_topic="문서 핵심 주제",
        )
        config = {"configurable": {"redis_client": AsyncMock()}}

        result = await negative_selection_module.check_main_topic_node(state, config)
        final_response = result["final_response"]

        assert final_response["negative_id_list"] == ["1", "2"]
        assert final_response["negative_sentence_list"] == [
            "핵심과 무관한 문장",
            "세 번째 문장",
        ]
        assert final_response["negative_sentence_reason"] == [
            "주제와 무관한 문장",
            "문장 매칭으로 복구",
        ]

    @pytest.mark.asyncio
    async def test_response_node_passes_through_existing_final_edit_html(self):
        html = "<p>수정된 문장입니다.</p>"
        state = {
            "is_session_init": True,
            "action": "edit_document",
            "response_type": "final_edit",
            "final_edit_response": html,
            "final_response": html,
            "query": "문장을 수정해줘",
            "redis_original_key": "",
        }
        config = {"configurable": {"redis_client": None}}

        result = await response_node_module.response_node(state, config)

        assert result["final_response"] == html
        assert result["final_edit_response"] == html
        assert "HTML 문서를 반환" in result["messages"][0].content

    def test_edit_result_normalization_filters_invalid_entries(self):
        original_document_list = [
            "첫 번째 문장",
            "두 번째 문장",
            "세 번째 문장",
        ]
        raw_edit_result = [
            {"sentence_idx": "1", "editted_sentence": "두 번째 문장을 수정함"},
            {"sentence_idx": "2", "editted_sentence": "세 번째 문장을 수정함"},
            {"sentence_idx": "x", "editted_sentence": "잘못된 인덱스"},
            {"sentence_idx": "1", "editted_sentence": "중복 수정"},
            {"sentence_idx": "1", "editted_sentence": "두 번째 문장"},
            {"sentence_idx": "0", "editted_sentence": ""},
            "invalid",
        ]

        normalized = edit_module._normalize_edit_document_list(
            raw_edit_result,
            original_document_list=original_document_list,
            allowed_indices={1},
        )

        assert normalized == [
            {
                "sentence_idx": 1,
                "editted_sentence": "두 번째 문장을 수정함",
            }
        ]
