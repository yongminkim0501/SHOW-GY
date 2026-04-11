from chatbot.document_normalizer import normalize_request_document
from chatbot.sevice import resolve_request_mode
from schemas.schema import ChatRequest, ContextPayload, CursorPayload, DeltaPayload, DocumentPayload


class TestRequestStandardization:
    def test_normalize_request_document_from_delta_builds_internal_shapes(self):
        request = ChatRequest(
            mode="chat",
            action="first",
            query="문서 평가해줘",
            doc=DocumentPayload(
                delta=DeltaPayload(
                    ops=[
                        {"insert": "첫 번째 문장입니다.\n"},
                        {"insert": "두 번째 문장입니다.\n"},
                    ]
                ),
                text_preview="첫 번째 문장입니다. 두 번째 문장입니다.",
            ),
        )

        normalized = normalize_request_document(request)

        assert normalized["source"] == "delta"
        assert "첫 번째 문장입니다." in normalized["plain_text"]
        assert normalized["html"].startswith('<div class="ql-editor">')
        assert isinstance(normalized["tree"], list)
        assert normalized["tree"]
        assert normalized["tree"][0]["type"] == "p"

    def test_resolve_request_mode_prefers_explicit_mode(self):
        request = ChatRequest(mode="chat", schema_version="1.1")
        assert resolve_request_mode(request) == "chat"

    def test_resolve_request_mode_infers_editor_from_delta_payload(self):
        request = ChatRequest(
            doc=DocumentPayload(
                delta=DeltaPayload(ops=[{"insert": "문장입니다.\n"}]),
                text_preview="문장입니다.",
            ),
            user_request="더 자연스럽게 수정해줘",
            cursor=CursorPayload(),
            context=ContextPayload(),
        )

        assert resolve_request_mode(request) == "editor"
