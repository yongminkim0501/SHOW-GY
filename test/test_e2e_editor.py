"""
e2e 테스트: 에디터 엔드포인트 (드래그 선택 편집 + Delta 입력 전체 문서 편집)
sentence_transformers 등 무거운 의존성 없이, chatbot 라우터만 마운트하여 테스트.
"""
import json
from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.v1.depends import get_current_user, get_chatbot_service
from api.v1.endpoints.business_router.chatbot.call import router as chatbot_router
from models import User
from service.chatbot.chatbot_service import ChatBotService


# --- fixtures ---

def _fake_user():
    user = MagicMock(spec=User)
    user.user_id = "test_user_001"
    return user


def _fake_chatbot_service():
    repo = AsyncMock()
    repo.check_session_exists = AsyncMock(return_value=False)
    repo.generate_chat_session = AsyncMock()
    repo.save_ai_chat_db = AsyncMock()
    repo.update_chat_session_for_title = AsyncMock()

    doc_service = AsyncMock()
    doc_service.parse_to_json_list = AsyncMock(return_value=[{"type": "paragraph", "content": "test"}])
    doc_service.convert_delta_to_html = AsyncMock(return_value="<p>Hello World</p>")

    return ChatBotService(repo=repo, document_service=doc_service)


# --- 경량 FastAPI 앱 (chatbot 라우터만) ---

app = FastAPI()
app.include_router(chatbot_router, prefix="/api/v1/chatbot")
app.dependency_overrides[get_current_user] = _fake_user
app.dependency_overrides[get_chatbot_service] = _fake_chatbot_service

client = TestClient(app)


def _mock_httpx_client(response_json: dict):
    """httpx.AsyncClient를 mock하여 지정된 JSON 응답을 반환하도록 설정."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = response_json

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    return mock_client


def _mock_httpx_stream_client():
    """httpx.AsyncClient를 mock하여 SSE 스트림 응답을 반환."""
    async def mock_aiter_lines():
        yield 'data: {"type": "token", "text": "안녕"}'
        yield 'data: {"type": "token", "text": "하세요"}'
        yield "data: [DONE]"

    mock_stream_response = AsyncMock()
    mock_stream_response.status_code = 200
    mock_stream_response.raise_for_status = MagicMock()
    mock_stream_response.aiter_lines = mock_aiter_lines
    mock_stream_response.__aenter__ = AsyncMock(return_value=mock_stream_response)
    mock_stream_response.__aexit__ = AsyncMock(return_value=False)

    mock_client = AsyncMock()
    mock_client.stream = MagicMock(return_value=mock_stream_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    return mock_client


# =====================================================================
# 1. POST /chatbot/editor — 드래그 선택 편집
# =====================================================================

class TestEditorSelection:

    AI_EDITOR_RESPONSE = {
        "operation": "rewrite_selection",
        "edits": [
            {
                "type": "apply_delta",
                "delta": {"ops": [{"retain": 10}, {"delete": 5}, {"insert": "수정된 텍스트"}]},
            }
        ],
        "explain": "선택 문장을 더 자연스럽게 다듬었습니다.",
    }

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_editor_rewrite(self, mock_cls):
        mock_cls.return_value = _mock_httpx_client(self.AI_EDITOR_RESPONSE)

        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "rewrite",
            "user_request": "더 자연스럽게 수정해줘",
            "cursor": {"range": {"index": 10, "length": 5}},
            "context": {
                "before_text": "앞 문맥",
                "selected_text": "선택 텍스트",
                "after_text": "뒤 문맥",
            },
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["operation"] == "rewrite_selection"
        assert len(data["edits"]) == 1
        ops = data["edits"][0]["delta"]["ops"]
        assert {"retain": 10} in ops
        assert {"delete": 5} in ops
        assert {"insert": "수정된 텍스트"} in ops
        print(f"[PASS] editor rewrite")

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_editor_delete(self, mock_cls):
        ai_resp = {
            "operation": "delete_selection",
            "edits": [{"type": "apply_delta", "delta": {"ops": [{"retain": 5}, {"delete": 10}]}}],
            "explain": "삭제했습니다.",
        }
        mock_cls.return_value = _mock_httpx_client(ai_resp)

        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "delete",
            "user_request": "이 문장 삭제해줘",
            "cursor": {"range": {"index": 5, "length": 10}},
        })

        assert resp.status_code == 200
        assert resp.json()["operation"] == "delete_selection"
        print("[PASS] editor delete")

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_editor_tone_change(self, mock_cls):
        ai_resp = {
            "operation": "tone_change_selection",
            "edits": [{"type": "apply_delta", "delta": {"ops": [{"retain": 0}, {"delete": 8}, {"insert": "변경됨"}]}}],
            "explain": "톤 변경 완료.",
        }
        mock_cls.return_value = _mock_httpx_client(ai_resp)

        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "tone_change",
            "user_request": "존댓말로 바꿔줘",
            "cursor": {"range": {"index": 0, "length": 8}},
            "context": {"before_text": "", "selected_text": "이거 해봐", "after_text": " 나머지"},
        })

        assert resp.status_code == 200
        assert resp.json()["operation"] == "tone_change_selection"
        print("[PASS] editor tone_change")

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_editor_summarize(self, mock_cls):
        ai_resp = {
            "operation": "summarize_selection",
            "edits": [{"type": "apply_delta", "delta": {"ops": [{"retain": 0}, {"delete": 20}, {"insert": "요약됨"}]}}],
            "explain": "요약 완료.",
        }
        mock_cls.return_value = _mock_httpx_client(ai_resp)

        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "summarize",
            "user_request": "요약해줘",
            "cursor": {"range": {"index": 0, "length": 20}},
            "context": {"before_text": "", "selected_text": "긴 문장이 여기에 있습니다 아주 길어요", "after_text": ""},
        })

        assert resp.status_code == 200
        assert resp.json()["operation"] == "summarize_selection"
        print("[PASS] editor summarize")

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_editor_insert(self, mock_cls):
        ai_resp = {
            "operation": "insert_text",
            "edits": [{"type": "apply_delta", "delta": {"ops": [{"retain": 15}, {"insert": "새 문장 삽입"}]}}],
            "explain": "삽입 완료.",
        }
        mock_cls.return_value = _mock_httpx_client(ai_resp)

        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "insert",
            "user_request": "여기에 문장 추가해줘",
            "cursor": {"range": {"index": 15, "length": 0}},
        })

        assert resp.status_code == 200
        assert resp.json()["operation"] == "insert_text"
        print("[PASS] editor insert")

    def test_editor_missing_cursor_returns_422(self):
        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "rewrite",
            "user_request": "수정해줘",
        })
        assert resp.status_code == 422
        print("[PASS] editor missing cursor → 422")

    def test_editor_missing_user_request_returns_422(self):
        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "rewrite",
            "cursor": {"range": {"index": 0, "length": 5}},
        })
        assert resp.status_code == 422
        print("[PASS] editor missing user_request → 422")

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_editor_without_context(self, mock_cls):
        """context 없이도 정상 동작해야 함 (optional 필드)."""
        ai_resp = {
            "operation": "rewrite_selection",
            "edits": [{"type": "apply_delta", "delta": {"ops": [{"retain": 0}, {"delete": 3}, {"insert": "OK"}]}}],
            "explain": "수정됨.",
        }
        mock_cls.return_value = _mock_httpx_client(ai_resp)

        resp = client.post("/api/v1/chatbot/editor", json={
            "intent": "rewrite",
            "user_request": "수정해줘",
            "cursor": {"range": {"index": 0, "length": 3}},
            # context 생략
        })

        assert resp.status_code == 200
        print("[PASS] editor without context")


# =====================================================================
# 2. POST /chatbot/call/astream — Delta 입력 전체 문서 편집
# =====================================================================

class TestCallAstreamWithDelta:

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_astream_with_doc_delta(self, mock_cls):
        mock_cls.return_value = _mock_httpx_stream_client()

        resp = client.post("/api/v1/chatbot/call/astream", json={
            "thread_id": "test_thread",
            "action": "first",
            "query": "이 문서 교정해줘",
            "doc_delta": {
                "ops": [
                    {"insert": "프로젝트 보고서"},
                    {"insert": "\n", "attributes": {"header": 1}},
                    {"insert": "본문 내용입니다.\n"},
                ]
            },
        })

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        assert "data:" in resp.text
        print(f"[PASS] astream with doc_delta: len={len(resp.text)}")

    @patch("service.chatbot.chatbot_service.httpx.AsyncClient")
    def test_astream_with_html_document(self, mock_cls):
        """기존 HTML document 방식 하위호환 확인."""
        mock_cls.return_value = _mock_httpx_stream_client()

        resp = client.post("/api/v1/chatbot/call/astream", json={
            "thread_id": "test_thread",
            "action": "first",
            "query": "교정해줘",
            "document": "<p>테스트 문서</p>",
        })

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        print("[PASS] astream with HTML document (backward compat)")

    def test_astream_no_document_no_delta_returns_422(self):
        """document도 doc_delta도 없으면 422."""
        resp = client.post("/api/v1/chatbot/call/astream", json={
            "thread_id": "test_thread",
            "action": "first",
            "query": "교정해줘",
        })
        assert resp.status_code == 422
        print("[PASS] astream without document or doc_delta → 422")

    def test_astream_no_query_returns_422(self):
        """action=first인데 query 없으면 422."""
        resp = client.post("/api/v1/chatbot/call/astream", json={
            "thread_id": "test_thread",
            "action": "first",
            "doc_delta": {"ops": [{"insert": "텍스트\n"}]},
        })
        assert resp.status_code == 422
        print("[PASS] astream no query → 422")


# =====================================================================
# 3. Delta → HTML 변환 단위 테스트 (서비스 레이어)
# =====================================================================

class TestDeltaToHtmlUnit:

    def test_basic_conversion(self):
        from service.document.document_converter import delta_to_html

        result = delta_to_html({"ops": [
            {"insert": "제목"},
            {"insert": "\n", "attributes": {"header": 1}},
            {"insert": "본문입니다.\n"},
        ]})

        assert "<h1>제목</h1>" in result
        assert "<p>본문입니다.</p>" in result
        print(f"[PASS] delta_to_html basic: {result}")

    def test_bold_italic(self):
        from service.document.document_converter import delta_to_html

        result = delta_to_html({"ops": [
            {"insert": "볼드", "attributes": {"bold": True}},
            {"insert": " "},
            {"insert": "이탤릭", "attributes": {"italic": True}},
            {"insert": "\n"},
        ]})

        assert "<strong>볼드</strong>" in result
        assert "<em>이탤릭</em>" in result
        print(f"[PASS] delta_to_html bold/italic")

    def test_list_grouping(self):
        from service.document.document_converter import delta_to_html

        result = delta_to_html({"ops": [
            {"insert": "A"},
            {"insert": "\n", "attributes": {"list": "bullet"}},
            {"insert": "B"},
            {"insert": "\n", "attributes": {"list": "bullet"}},
        ]})

        assert "<ul>" in result
        assert "<li>A</li>" in result
        assert "<li>B</li>" in result
        assert "</ul>" in result
        print(f"[PASS] delta_to_html list grouping")

    def test_empty_delta(self):
        from service.document.document_converter import delta_to_html

        assert delta_to_html({"ops": []}) == ""
        assert delta_to_html({}) == ""
        print("[PASS] delta_to_html empty")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
