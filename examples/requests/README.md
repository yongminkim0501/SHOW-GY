# Local Request Samples

순서대로 테스트하면 됩니다.

1. `chatbot_first.json`
2. 응답에서 `topic_id`를 골라 `chatbot_selection_main_topic.json`에 넣기
3. 응답에서 `negative_id`를 골라 `chatbot_selection_negative_topic.json`에 넣기
4. `chatbot_edit_document.json`

에디터 델타 편집은 `chatbot_editor_rewrite.json`을 `/api/v1/chatbot/editor/request`로 보내면 됩니다.
권장 방식은 `mode=editor`를 넣고 `/api/v1/chatbot/request`로 보내는 것입니다.
