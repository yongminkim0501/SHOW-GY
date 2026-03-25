# AI 서버 변경 내역 (2025-03-25)

## 1. 포맷 보존 서지컬 삭제 (Delta 포맷 유지)

### 문제
- 부정문 제거 후 문서를 `<p>text</p>` HTML로 재조립 → `html_to_delta()` 변환 시 bold, size 등 서식 전부 유실

### 해결
- AI가 삭제한 문장 텍스트 리스트(`removed_sentences`)를 백엔드에 반환
- 백엔드가 원본 Delta에서 해당 텍스트만 문자 단위로 삭제 → 서식 보존

### 변경 파일
- **`chatbot/states/state.py`**: `EditState`, `LangGraphState`에 `removed_sentences: list[str]` 필드 추가
- **`chatbot/nodes/sub_edit_node.py`**: 실제 삭제된 문장을 `removed_sentences`로 반환
- **`chatbot/states/state_exchange.py`**: `call_edit_sub_graph_node`에서 `removed_sentences`를 서브그래프 결과에서 추출하여 메인 state로 전달
- **`chatbot/nodes/state_exchange_node.py`**: `transform_main_from_edit`에서 `removed_sentences` 패스스루

---

## 2. 세션 내 대화형 메시지 라우팅 수정

### 문제
- 기존 세션에서 "아냐 그거 말고 다시", "저거 말고 다른 문장 찾아봐" 같은 대화형 메시지가 임베딩 유사도 체크(threshold 0.6)에서 탈락 → EXCEPTION으로 빠져서 질의문 분석 응답 반환

### 해결 (3단계 방어)
1. **`chatbot/sevice.py`** (`first_action`): 기존 세션 재사용 시 `input_check = True`로 설정하여 임베딩 체크 우회
2. **`chatbot/nodes/rule_node.py`** (`first_query_direction_check_node`): `input_check`가 이미 True이면 임베딩 체크 스킵 (덮어쓰기 방지)
3. **`chatbot/prompts/prompt.py`** (`exception_handler_prompt`): RESTART 예시 보강 + "애매하면 RESTART 우선" 지시

---

## 3. 부정문 선정 정확도 향상

### 문제
- LLM이 문서 마지막 문장(예: "아 근데 치킨 먹고 싶다")을 부정문으로 못 잡음

### 해결
- **`chatbot/langchain_service/tools/negative_selection_tool.py`**: 문서를 Python 리스트 대신 `[0] 문장\n[1] 문장...` 형태로 명시적 번호 매겨서 LLM에 전달
- **`chatbot/prompts/prompt.py`** (`negative_selection_prompt`):
  - "일상적인 잡담, 개인적인 감상" 케이스 명시
  - "모든 문장을 [0]부터 마지막까지 빠짐없이 검토" 강조
  - "해당 문장이 없으면 빈 리스트 반환" 규칙 추가
