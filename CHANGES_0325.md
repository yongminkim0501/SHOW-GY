# 백엔드 서버 변경 내역 (2025-03-25)

## 1. 포맷 보존 서지컬 삭제 (Delta 포맷 유지)

### 문제
- AI가 편집 결과를 plain HTML로 반환 → `html_to_delta()` 변환 시 bold, size 등 서식 전부 유실
- 프론트에서 `quill.setContents(delta)` 호출 시 포맷 없는 문서로 교체됨

### 해결
- 최초 요청(`request_llm`) 시 프론트가 보낸 원본 `delta_document`를 세션별로 저장
- AI가 `removed_sentences`(삭제한 문장 리스트)를 반환하면, 원본 Delta에서 해당 텍스트만 문자 단위로 제거
- 서식(bold, italic, size, color 등) attributes가 그대로 유지된 Delta를 프론트에 반환

### 변경 파일
- **`service/document/document_converter.py`**:
  - `remove_sentences_from_delta(delta, sentences)` 함수 추가
  - Delta ops의 전체 텍스트 → 문자별 (op_index, char_offset) 매핑 → 삭제 대상 문자 집합 계산 → 남은 문자로 새 ops 생성 (attributes 유지)
- **`service/chatbot/chatbot_service.py`**:
  - `ChatBotService._session_deltas`: 세션별 원본 Delta 저장 dict 추가
  - `request_llm()`: 최초 요청 시 `delta_document` 저장
  - `request_llm_follow_up()`: `final_edit` 응답 시 원본 Delta + `removed_sentences`로 서지컬 삭제 실행
  - `llm_response_serialization()`: `final_response`가 이미 Delta dict(ops 포함)이면 `html_to_delta()` 변환 스킵

### 데이터 흐름
```
프론트 Delta(bold,size) → 백엔드 저장(_session_deltas)
→ AI가 부정문 제거 후 removed_sentences 반환
→ 백엔드가 원본 Delta에서 해당 텍스트만 문자 단위로 삭제
→ 서식 보존된 Delta를 프론트에 반환
→ 프론트 quill.setContents(delta) → 포맷 유지
```
