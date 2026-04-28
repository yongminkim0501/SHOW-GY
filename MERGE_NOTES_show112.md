# Merge Notes — `develop` → `feat/show-112`

`origin/develop`(최신: 298aef9)을 `feat/show-112`(456015e) 위로 머지하면서 발생한 23개 충돌의 해결 내역.

머지 베이스: `17b374b`. develop은 10커밋, feat/show-112는 5커밋 분기.

---

## 전체 방향

**develop을 베이스로 두고 feat/show-112가 추가한 신기능만 흡수.**

- develop = 챗봇 QA를 통해 진화한 검증된 코드 (실제 운영에서 발견된 버그/엣지케이스 처치 누적)
- feat/show-112 = 팀원의 신규 커밋 (단순화/리팩토링 + 새 기능 도입)
- feat/show-112가 develop을 단순화한 부분(exception_route 단순화, heavy_weight_llm_node 제거, legacy 필드 제거, env 분기 제거 등)은 모두 거부 → develop 유지
- feat/show-112가 develop에 없는 새 기능을 추가한 것만 흡수

---

## 핵심 설계 결정

### 결정 1 — `resolve_request_mode` 라우팅 채택 (feat/show-112)

`chatbot/sevice.py`에 신설된 `resolve_request_mode(request)` 채택. 우선순위:
1. 명시 `request.mode` ∈ {chat, editor}
2. `schema_version` ∈ {1.0, 1.1} → editor
3. payload 휴리스틱 (`doc.delta + user_request + cursor` 모두 존재) → editor
4. 기본 chat

**이유**: 챗봇은 프론트가 매 요청마다 chat/editor 라벨링하는 모델이 아님. 휴리스틱이 의도가 아니라 능력(editor 작업이 가능한 페이로드인지)을 판단하므로 안전.

**적용**:
- `mode` 필드는 `Optional` 유지 (Required로 승격하지 말 것)
- `/chatbot/request`의 `response_model`은 `Any` 유지 (chat→LLMResponse, editor→dict 둘 다 반환 허용)
- 응답 구분은 `response_type`(chat) vs `operation`(editor) 키 존재 여부로
- develop의 schema_version 거부 로직(`if request.schema_version in {"1.0","1.1"}: raise 400`)은 모두 삭제

### 결정 2 — `get_chat_model("task")` DI 패턴 채택 (feat/show-112)

`chatbot/config/model_router.py`의 `get_chat_model(task)` 팩토리(@lru_cache) 채택. 12개 태스크 키 정의(`default_fast/default_heavy/decision/search_query/main_topic/negative_selection/edit/edit_fallback/editor_delta/title/html_render/exception`). 환경변수 `MODEL_BACKEND_<TASK>`, `MODEL_NAME_<TASK>`로 백엔드(groq/openai/internal) × 모델명을 태스크별 독립 설정.

**이유**: 태스크별로 다른 모델/백엔드 사용 가능, 테스트 시 mock 주입 용이, 환경변수 기반 런타임 전환 가능.

**적용**:
- `from chatbot.config.llm import fast_model/heavy_model` 직접 import 라인 모두 제거
- `from chatbot.config.model_router import get_chat_model` + `chain = prompt | get_chat_model("task_name") | parser` 패턴으로 통일
- `chatbot/config/llm.py`는 `heavy_model = get_chat_model("default_heavy")` 어댑터로 backwards-compat 유지
- develop이 추가한 `chatbot/handlers/simple_handlers.py`는 어댑터에 의존해 그대로 유지 (DI 통일은 별도 후속 작업)

### 결정 3 — develop 베이스 + feat/show-112 신기능 흡수

| 카테고리 | 처리 |
|---|---|
| Exception 흐름 (`exception_route` 3-way + `heavy_weight_llm_node` + `exception_next_action`) | develop 유지 |
| LangGraphState legacy 필드 (`data`, `iteration_count`, `selection`, 등) | develop 유지 (정리는 별도 PR) |
| 체크포인터 env 분기 (production: Redis / else: local) | develop 유지 |
| Ban 필터 (`ban_word_check`/`list`/`context`) | develop 유지 |
| `reference_sources`, `removed_sentences` | develop 유지 |
| feat/show-112 추가 흡수 | `chatbot_editor_request` + editor delta 흐름, model_router DI, FAISS 기반 input_document RAG, `FlatNode.attrs`, `ChatRequest.mode`, `document_normalizer.py` |

### 결정 4 — `selected_negative_id` 다중 선택 지원

- `LangGraphState`에 `selected_negative_id: str = Field(default="")` 추가
- 기존 dead 필드 `negative_sentence_id: List[str]` 제거 (선언만 있고 read 0건)
- `chatbot/sevice.py`의 `selection_negative_topic`은 develop의 다중 선택 파싱 로직 유지 (`raw_ids = "1,3,5"` 쉼표 구분)
- `chatbot/nodes/state_exchange_node.py`의 매칭은 단일 비교 → set 매칭으로 변형:
  ```python
  selected_set = {s.strip() for s in str(selected_negative_id).split(",") if s.strip()}
  if str(item.get("id", "")) in selected_set
  ```
  → `"3"` 단일도 `"1,3,5"` 다중도 모두 동작

---

## 파일별 해결 내역 (충돌 23개)

| 파일 | 처리 | 비고 |
|---|---|---|
| `README.md` | feat/show-112 버전 → `README_show112.md`로 리네임 | develop의 삭제는 거부 |
| `schemas/schema.py` | feat/show-112 베이스 + develop 4필드 union | `delta_document`, `style_profile`, `ban_word_list`, `ban_context` 흡수 |
| `chatbot/langchain_service/repos/redis_common_repo.py` | feat/show-112 베이스 (LF + attrs 처리) + develop 1줄 | `edited_sentence` 호환 한 줄 |
| `chatbot/config/llm.py` | feat/show-112 어댑터 채택 (3줄) | model_router 위임 |
| `api/v1/endpoints/llm.py` | feat/show-112 베이스(resolve_request_mode dispatch) + develop의 evaluator 엔드포인트 흡수 | `/evaluator/build-profile`, `/evaluator/ocr-math` 보존 |
| `core/config.py` | develop 베이스 + feat/show-112 환경변수 흡수 | `OPENAI_*`, `MODEL_BACKEND_*`, `MODEL_NAME_*`, `INTERNAL_*` 추가 |
| `chatbot/states/state.py` | develop 베이스 + 결정 4 적용 | `selected_negative_id` 추가, `negative_sentence_id` 제거 |
| `chatbot/routes/route.py` | develop 그대로 | 3-way 라우터 살림 |
| `chatbot/workflows/workflow.py` | develop 그대로 | env 체크포인터 + 3-way + heavy_weight_llm 살림 |
| `chatbot/workflows/redis_saver_config.py` | feat/show-112 채택 | develop 무변경 (CRLF 노이즈로 UU) |
| `chatbot/workflows/sub_main_topic_selection_workflow.py` | feat/show-112 채택 | 동일 |
| `chatbot/sevice.py` | develop 베이스 + 4지점 패치 | `_is_editor_delta_request` payload 기반으로 변경, `resolve_request_mode` 신규 추가, DI 적용 |
| `chatbot/nodes/node.py` | develop 베이스 + DI 3곳 | decision/html_render/exception |
| `chatbot/nodes/sub_edit_node.py` | develop 베이스 + DI 1곳 | edit_fallback |
| `chatbot/nodes/sub_exception_node.py` | develop 베이스 + DI 1곳 | exception |
| `chatbot/nodes/sub_negative_selection_node.py` | feat/show-112 채택 | develop 무변경 |
| `chatbot/nodes/sub_topic_selection_node.py` | develop 베이스 + RAG 통합 | `input_document_rag_tool` 함수 3개 import + `input_document_node`/`input_document_dispatcher_node`/`generate_query_node` 변경 |
| `chatbot/langchain_service/tools/edit_tool.py` | feat/show-112 채택 | develop 무변경 |
| `chatbot/langchain_service/tools/tool.py` | feat/show-112 채택 | `get_chat_model("title")` |
| `chatbot/langchain_service/tools/main_topic_tool.py` | develop 베이스 + DI 2줄 | `search_query`, `main_topic` task |
| `chatbot/langchain_service/tools/negative_selection_tool.py` | develop 베이스 + DI 2줄 | `negative_selection` task, numbered_document 보존 |
| `chatbot/langchain_service/tools/exception_tool.py` | feat/show-112 아키텍처(lazy + 폴백) + develop의 8 카테고리 임베딩 쿼리 | "재평가/문서수정" 의도 포착 보존 |
| `chatbot/langchain_service/tools/response_tool.py` | feat/show-112 채택 | PDF 존재 검사 + path 정리 |

추가 패치 (충돌 외):
- `chatbot/nodes/state_exchange_node.py` — 결정 4 마무리 (set 매칭으로 변형)

---

## 검증

- 모든 staged 파일 Python ast 파싱 ✅
- 모듈 간 참조 일관성 검사 ✅
  - `get_chat_model("...")` 사용된 task 키 10개 모두 model_router 정의됨
  - RAG 함수 3개 정의-사용 일치
  - `selected_negative_id` 정의 + dead 필드 제거 확인
  - `resolve_request_mode` sevice.py 정의 + endpoint import 확인

런타임 검증(import/테스트/실 동작)은 본 PR 머지 후 별도 진행.

---

## 후속 작업 (이번 PR 범위 밖)

1. **`LLM_PROVIDER=gemini` × `model_router` 통합** — develop은 `LLM_PROVIDER` ∈ {groq, gemini} 분기를 `chatbot/config/llm.py`에서 처리했고, feat/show-112의 `model_router`는 {groq, openai, internal}만 지원. gemini를 model_router에도 추가 필요.
2. **`simple_handlers.py` DI 통일** — develop이 추가한 `chatbot/handlers/simple_handlers.py`는 7군데에서 `from chatbot.config.llm import fast_model` 직접 import 사용. 어댑터로 동작하지만 DI 일관성을 위해 `get_chat_model("...")`로 변환하는 청소 PR 필요.
3. **LangGraphState legacy 필드 정리** — `data`, `iteration_count`, `redis_tagged_key`, `extract_topic`, `selection`, `selection_bool` 등 사용처 검증 후 제거.
