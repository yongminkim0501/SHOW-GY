# SHOW-GY AI LangGraph 의사결정 맵

> 시각화 가이드용. show-gy-AI(main 브랜치) 기준 챗봇/문서 워크플로우 **모든 노드·엣지·분기·정책 시점**을 정리.
> 각 항목은 `파일:라인` 형식으로 코드 위치를 명시.

---

## 0. 시스템 오버뷰

show-gy-AI의 챗봇은 **단일 그래프가 아니다.** 5층 구조로 갈라진다:

| 계층 | 단위 | 역할 |
|---|---|---|
| **L0. 라우팅 게이트** | `sevice.py:chatbot_request` | 키워드 매칭 → 워크플로우/심플핸들러 분기 |
| **L1. 메인 LangGraph** | `workflow.py` (StateGraph) | 구조화된 다단계 문서 작업 |
| **L2. 서브 LangGraphs** (4개) | sub_*.py | 메인의 각 분기에서 호출되는 sub-StateGraph |
| **L3. Simple Handlers** | `simple_handlers.py` | LangGraph 우회. 단일 LLM 호출 |
| **L4. Post-process** | `ban_check_node` | 응답 직전 금칙어 마스킹 (정책 게이트) |

**그래프 컴파일 진입점**: `chatbot/workflows/workflow.py:25-87`
**Checkpointer**: `AsyncRedisSaver` (운영) / `MemorySaver` (로컬) — `redis_saver_config.py`

---

## 1. L0 — 라우팅 게이트 (LangGraph 진입 전)

사용자 첫 쿼리(`action == "first"`)는 **LangGraph 진입 전에 두 단계로 분기**된다.

### 1.1 키워드 빠른 매칭 (LLM 호출 없음)

`sevice.py:670-720`

```python
fast_intent = None
if any(k.lower() in q_lower for k in _LEADER_STYLE_KEYWORDS):
    fast_intent = "APPLY_LEADER_STYLE"
elif q_lower in ("안녕", "안녕하세요", "고마워", "감사", "도움말", "help"):
    fast_intent = "GENERAL_CHAT"
elif _is_main_workflow_query(q_lower):    # "분석/주제/부정문"
    fast_intent = "WORKFLOW"
elif _is_flexible_document_query(q_lower):# "요약/수정/추가/검색"
    fast_intent = "FLEX_DOCUMENT"
```

| fast_intent | 다음 단계 | 비고 |
|---|---|---|
| `WORKFLOW` | → L1 메인 LangGraph (`first_action`) | 구조화된 분석 |
| `APPLY_LEADER_STYLE` | → L3 `handle_apply_leader_style` | 팀장 스타일 적용 |
| `GENERAL_CHAT` | → L3 `handle_general_chat` | 인사/도움말 |
| `FLEX_DOCUMENT` | → L3 `handle_flexible_document_task` | 자유 문서 작업 |
| (매칭 실패) | → 1.2 LLM 분류기 | 애매한 쿼리 |

### 1.2 LLM 분류기 (`classify_intent`)

`handlers/simple_handlers.py:162-183`

LLM이 8개 카테고리 중 하나로 분류:

| 분류 | 처리 경로 | LLM |
|---|---|---|
| `MAIN_TOPIC` | L1 WORKFLOW | ✅ |
| `NEGATIVE_SELECTION` | L1 WORKFLOW | ✅ |
| `EDIT_DOCUMENT` | L1 WORKFLOW | ✅ |
| `FLEX_DOCUMENT` | L3 simple | ✅ |
| `SUMMARY` | L3 `handle_summary` | ✅ |
| `QA` | L3 `handle_qa` | ✅ (2회: 검증+답변) |
| `GENERAL_CHAT` | L3 simple | ✅ |
| `EXCEPTION` | L1 WORKFLOW (예외 경로) | — |

**시각화 힌트**: 1.1은 정규식/문자열 매칭(파란색), 1.2는 LLM(주황색)으로 색상 구분 권장.

---

## 2. L1 — 메인 LangGraph

`chatbot/workflows/workflow.py`

### 2.1 노드 목록

| # | 노드명 | 함수 | 위치 | 분류 | 역할 |
|---|---|---|---|---|---|
| 1 | `filtering` | `f_word_filter_node` | `rule_node.py:11` | 🟦 정책 | 욕설/금칙어 사전 차단 |
| 2 | `direction_check` | `first_query_direction_check_node` | `rule_node.py:27` | 🟦 정책 | 임베딩 유사도 (쿼리가 문서 범위 내?) |
| 3 | `style_intent` | `style_intent_node` | `rule_node.py:134` | 🟦 정책 | 팀장 스타일 의도 감지 → `style_directive` 생성 |
| 4 | `light_weight_llm` | `light_weight_llm_node` | `node.py:59` | 🟪 I/O | 문서를 Redis 저장 + 문장 목록 파싱 |
| 5 | `dispatcher` | `dispatcher_node` | `node.py:18` | 🟧 LLM | 사용자 action/classification 확인, 필요시 LLM 재분류 |
| 6 | `selection_main_topic` | (서브그래프 래퍼) | `workflow.py:34` | 🟥 서브 | → §3.1 |
| 7 | `negative_selection` | (서브그래프 래퍼) | `workflow.py:36` | 🟥 서브 | → §3.2 |
| 8 | `transform_to_edit` | `transform_negative_to_edit` | `state_exchange_node.py:137` | 🟫 변환 | NegativeState → EditState |
| 9 | `edit_sub_graph` | `call_edit_sub_graph_node` | `state_exchange_node.py:68` | 🟥 서브 | → §3.3 |
| 10 | `transform_from_edit` | `transform_main_from_edit` | `state_exchange_node.py:189` | 🟫 변환 | EditState → LangGraphState |
| 11 | `exception` | (서브그래프 래퍼) | `workflow.py:42` | 🟥 서브 | → §3.4 |
| 12 | `heavy_weight_llm` | `heavy_weight_llm_node` | `node.py:218` | ⬜ stub | (미구현 fallback) |
| 13 | `response_node` | `response_node` | `node.py:92` | 🟧 LLM | 응답 렌더링 (HTML 생성은 `html_render` 모델) |
| 14 | `ban_check` | `ban_check_node` | `rule_node.py:216` | 🟦 정책 | 금칙어/문맥 마스킹 (응답 직전) |

**색상 범례 (시각화용)**:
- 🟦 정책 노드 — 게이팅, LLM 없음 (rule-based)
- 🟪 I/O 노드 — Redis/DB 입출력
- 🟧 LLM 노드 — LLM 호출
- 🟥 서브그래프 — nested StateGraph
- 🟫 변환 노드 — State 스키마 변환
- ⬜ stub — 미사용/예약

### 2.2 엣지 구조

**선형 엣지** (`workflow.py:47-74`):

```
START
  → filtering
  → direction_check
  → style_intent
  → light_weight_llm
  → dispatcher  ◀━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
                                              ┃ (재진입)
  selection_main_topic  ━━━━━━━━━━━━━━━━━━━━━┫
  negative_selection    ━━━━━━━━━━━━━━━━━━━━━┫
  transform_from_edit   ━━━━━━━━━━━━━━━━━━━━━┛

  transform_to_edit → edit_sub_graph → transform_from_edit

  heavy_weight_llm → ban_check
  response_node    → ban_check
  ban_check        → END
```

**조건부 분기 1 — `dispatcher_router`** (`route.py:37-56`):

라우팅 우선순위 (위에서부터 평가):

| 조건 | 분기 |
|---|---|
| `response_type` 이미 설정됨 | `RESPONSE` |
| `classification == "EXCEPTION"` 또는 `f_word_check` 또는 `not input_check` | `EXCEPTION` |
| `action ∈ {main_topic, selection_main_topic}` | `MAIN_TOPIC` |
| `action == "negative_selection"` | `NEGATIVE_SELECTION` |
| `action == "edit_document"` | `EDIT_DOCUMENT` |
| `classification == "MAIN_TOPIC"` | `MAIN_TOPIC` |
| `classification == "NEGATIVE_SELECTION"` | `NEGATIVE_SELECTION` |
| `classification == "EDIT_DOCUMENT"` | `EDIT_DOCUMENT` |
| (그 외 모두) | `RESPONSE` |

분기 매핑:
```
MAIN_TOPIC         → selection_main_topic
NEGATIVE_SELECTION → negative_selection
EDIT_DOCUMENT      → transform_to_edit
EXCEPTION          → exception
RESPONSE           → response_node
```

**조건부 분기 2 — `exception_route`** (`route.py:28-36`):

`exception` 서브그래프 종료 후:

| `exception_next_action` | 분기 |
|---|---|
| `"RESTART"` | → `light_weight_llm` (문서 재분석) |
| `"EDIT"` | → `heavy_weight_llm` (추가 편집) |
| `"GENERAL"` (그 외) | → `dispatcher` (응답으로 진행) |

### 2.3 메인 그래프 Mermaid

```mermaid
flowchart TB
    START([START]) --> filtering
    filtering[filtering<br/>욕설 필터]
    direction_check[direction_check<br/>유사도 검증]
    style_intent[style_intent<br/>팀장 스타일 의도]
    light_weight_llm[light_weight_llm<br/>Redis 저장]
    dispatcher{dispatcher<br/>라우터}

    filtering --> direction_check
    direction_check --> style_intent
    style_intent --> light_weight_llm
    light_weight_llm --> dispatcher

    dispatcher -->|MAIN_TOPIC| selection_main_topic[[selection_main_topic<br/>서브그래프]]
    dispatcher -->|NEGATIVE_SELECTION| negative_selection[[negative_selection<br/>서브그래프]]
    dispatcher -->|EDIT_DOCUMENT| transform_to_edit
    dispatcher -->|EXCEPTION| exception[[exception<br/>서브그래프]]
    dispatcher -->|RESPONSE| response_node

    transform_to_edit --> edit_sub_graph[[edit_sub_graph<br/>서브그래프]]
    edit_sub_graph --> transform_from_edit

    selection_main_topic --> dispatcher
    negative_selection --> dispatcher
    transform_from_edit --> dispatcher

    exception -.->|RESTART| light_weight_llm
    exception -.->|EDIT| heavy_weight_llm
    exception -.->|GENERAL| dispatcher

    heavy_weight_llm --> ban_check
    response_node[response_node<br/>응답 렌더링] --> ban_check
    ban_check[ban_check<br/>금칙어 마스킹]
    ban_check --> END([END])
```

---

## 3. L2 — 서브 LangGraphs

### 3.1 `sub_selection_topic_graph` (주제문 5개 생성)

`workflows/sub_main_topic_selection_workflow.py:9-40`
**State**: `MainTopicState`

| 노드 | 함수 | 위치 | 분류 | 외부 의존 |
|---|---|---|---|---|
| `generate_search_node` | `generate_query_node` | `sub_topic_selection_node.py:21` | 🟧 LLM | search_query 모델 |
| `input_document_dispatcher_node` | (라우터) | — | 🟦 정책 | — |
| `input_document_node` | (입력 문서 추출) | — | 🟧 LLM | — |
| `parallel_search_node` | `parallel_search_node` | `sub_topic_selection_node.py:42` | 🟪 외부 | Google CSE, Naver, Jina Reader, Jina Reranker v3 |
| `5_topic_sentence_node` | `topic_generation_node` | — | 🟧 LLM | main_topic 모델 |

**엣지** (조건부: `conditional_input_document_route`, `route.py:12-16`):

```mermaid
flowchart TB
    START([START]) --> generate_search_node
    generate_search_node[generate_search<br/>검색어 생성] --> input_document_dispatcher{입력 문서<br/>있나?}
    input_document_dispatcher -->|있음| input_document_node[input_document<br/>내부 RAG]
    input_document_dispatcher -->|없음| parallel_search_node
    input_document_node --> parallel_search_node[parallel_search<br/>Google+Naver+Jina]
    parallel_search_node --> topic_5[5_topic_sentence<br/>주제문 5개]
    topic_5 --> END([END])
```

**결과**: `response_type="selection_main_topic"`, `final_response=[주제문5개]`

---

### 3.2 `negative_sub_graph` (부정문 선정)

`workflows/sub_negative_selection_workflow.py:6-13`
**State**: `NegativeState`

| 노드 | 함수 | 위치 | 분류 |
|---|---|---|---|
| `check_main_topic_node` | `check_main_topic_node` | `sub_negative_selection_node.py:93` | 🟧 LLM (`negative_selection` 모델, `check_document_by_main_topic` tool) |

```mermaid
flowchart LR
    START([START]) --> check_main_topic[check_main_topic<br/>주제문 vs 문장 비교]
    check_main_topic --> END([END])
```

**결과**: `response_type="selection_negative_sentence"`, `final_response={negative_id_list, ..., highlighted_html}`

---

### 3.3 `edit_sub_graph` (편집)

`workflows/sub_edit_workflow.py:6-15`
**State**: `EditState`

| 노드 | 함수 | 위치 | 분류 |
|---|---|---|---|
| `edit_dispatcher_node` | `edit_dispatcher_node` | `sub_edit_node.py:30` | 🟦 정책 (부정문 존재 확인, fallback 결정) |
| `edit_node` | `edit_node_by_negative_main_topic` | `sub_edit_node.py:88` | 🟧 LLM (`edit` 또는 `edit_fallback` 모델, `edit_tool_by_negative_sentence_not_reason` tool) |

```mermaid
flowchart LR
    START([START]) --> edit_dispatcher[edit_dispatcher<br/>부정문 존재 확인]
    edit_dispatcher --> edit_node[edit_node<br/>수정안 생성<br/>or fallback]
    edit_node --> END([END])
```

**결과**: `response_type="final_edit"`, `final_response=[수정문장들]`, `removed_sentences=[삭제]`

---

### 3.4 `exception_sub_graph` (예외 처리)

`workflows/sub_exception_workflow.py:7-27`
**State**: `ExceptionState`

| 노드 | 함수 | 위치 | 분류 |
|---|---|---|---|
| `context_analysis_node` | `context_analysis_node` | `context_analysis_node.py:6` | 🟪 외부 (스타일 가이드 벡터 검색) |
| `exception_filter_response_node` | `exception_first_response_node` | `sub_exception_node.py:9` | 🟦 정책 (고정 메시지) |
| `exception_query_analytics` | `analytics_node` | `sub_exception_node.py:63` | 🟧 LLM (`exception` 모델) |

**조건부**: `exception_dispatcher_node` (`sub_exception_node.py:25-31`)

```mermaid
flowchart TB
    START([START]) --> context_analysis[context_analysis<br/>스타일 가이드 검색]
    context_analysis --> exception_dispatcher{욕설 또는<br/>유사도 실패?}
    exception_dispatcher -->|예| filter_response[exception_filter_response<br/>고정 에러 메시지]
    exception_dispatcher -->|아니오| analytics[exception_query_analytics<br/>쿼리 재분석]
    filter_response --> END([END])
    analytics --> END
```

**결과**: `response_type="exception"`, `final_response="에러 메시지"`

---

## 4. L3 — Simple Handlers (LangGraph 우회)

`chatbot/handlers/simple_handlers.py`

LangGraph 없이 **단일 LLM 호출**로 응답. 구조화된 UI 선택 루프가 필요 없는 경우.

| 핸들러 | 라인 | 호출 횟수 | response_type |
|---|---|---|---|
| `handle_summary` | 207-221 | 1 LLM | `summary` |
| `handle_qa` | 308-337 | 2 LLM (검증+답변) | `qa` |
| `handle_general_chat` | 381-407 | 2 LLM (검증+응답) | `general_chat` |
| `handle_apply_leader_style` | 450+ | 1 LLM | `apply_leader_style` |
| `handle_flexible_document_task` | 249-265 | 1 LLM | `flex_document` |
| `handle_editor_delta_request` | 242-294 | 0~1 LLM (delete면 LLM 없음) | (delta ops) |

**시각화 힌트**: simple handlers는 L1과 다른 경로(곡선)로 표시하면 분리가 명확.

---

## 5. L4 — `ban_check` (응답 직전 정책 게이트)

`rule_node.py:216-266`

**모든 응답이 통과**해야 하는 마지막 관문. 메인 LangGraph에서는 명시적 노드이고, simple handler 결과도 동일 로직을 거친다 (sevice 측에서 동등 호출).

처리 단계:
1. **단어 매칭** — `state.ban_word_list`에서 정확한 substring → 같은 길이의 `*`로 치환
2. **문맥 LLM 판정** — `state.ban_context` 패턴을 `decision` 모델로 검사

위반 발견 시: `final_response`에 마스킹된 텍스트 + 경고 부착, `ban_violation` 필드 채움.

```mermaid
flowchart TB
    in([응답 텍스트]) --> word_mask[정확한 단어 매칭<br/>→ '*' 치환]
    word_mask --> context_check[문맥 LLM 판정]
    context_check --> violated{위반?}
    violated -->|예| mask[마스킹 +<br/>경고 부착]
    violated -->|아니오| pass[통과]
    mask --> END([END])
    pass --> END
```

**메모리 정책 컨텍스트** (이전 결정):
- **A 정책**: 스타일은 명시 요청 시만, 금칙은 항상 — `style_intent_node` + `ban_check_node`가 처리

---

## 6. State 스키마

### LangGraphState (메인) — `chatbot/states/state.py:14-68`

| 필드 | 타입 | 의미 |
|---|---|---|
| `query` | `str?` | 사용자 입력 |
| `document` | `str` | 원본 HTML 문서 |
| `html_list` | `list[dict]` | 파싱된 문서 트리 (문단/문장 ID) |
| `last_hash` | `str` | 문서 해시 (변경 감지) |
| `redis_original_key` | `str` | Redis 문서 저장 키 |
| `iteration_count` | `int` | 무한 루프 방지 |
| `classification` | `str` | LLM 분류 결과 |
| `action` | `str` | UI 명시 다음 행동 |
| `response_type` | `str` | 응답 타입 식별자 |
| `final_response` | `Any?` | 최종 응답 페이로드 |
| `final_edit_response` | `Any?` | 편집 결과 |
| `removed_sentences` | `list[str]` | 삭제 문장 |
| `reference_sources` | `list[dict]` | 검색 출처 |
| `messages` | `list[BaseMessage]` | LangChain 메시지 히스토리 |
| `is_session_init` | `bool` | 세션 초기화 여부 |
| `ai_generated_title` | `str` | 세션 제목 |
| `style_profile` | `str` | 팀장 스타일 가이드 |
| `input_check` | `bool` | 유사도 검증 통과 여부 |
| `input_docs_check` | `bool` | 입력 문서 포함 여부 |
| `input_docs` | `str` | 입력 보충 문서 |
| `f_word_check` | `bool` | 욕설 적중 여부 |
| `ban_word_check` | `bool` | 금칙어 적중 여부 |
| `ban_word_list` | `list[str]` | 금칙어 목록 (backend) |
| `ban_context` | `Any` | 금칙 문맥 패턴 (backend) |
| `ban_violation` | `dict` | ban_check 결과 |
| `apply_team_style` | `bool` | 팀장 스타일 적용 의도 |
| `style_directive` | `str` | 시스템 프롬프트 주입 가이드 |
| `selected_topic_id` | `str` | 선택된 주제문 ID |
| `selected_negative_id` | `str` | 선택된 부정문 ID들 ("1,3,5") |
| `exception_next_action` | `"RESTART"\|"EDIT"\|"GENERAL"?` | 예외 후 행동 |
| `main_topic` | `str` | 선택된 주제문 텍스트 |

### 서브 State 요약

| State | 파일:라인 | 핵심 필드 |
|---|---|---|
| `MainTopicState` | `state.py:70-88` | `main_topic[5]`, `search_query`, `reference_sources` |
| `NegativeState` | `state.py:90-98` | `main_topic`, `negative_sentence_list[]` |
| `EditState` | `state.py:100-111` | `negative_sentence_list[]`, `final_edit_response[]`, `use_internal_llm` (fallback flag) |
| `ExceptionState` | `state.py:113-123` | `previous_action`, `exception_query`, `err_msg` |

---

## 7. Model Router (의사결정: 어떤 LLM을 부를 것인가)

`chatbot/config/model_router.py:85-175`

각 노드는 **태스크 이름**으로 LLM을 요청 (`get_chat_model("decision")`). 태스크 → 백엔드 → 모델은 환경변수 기반 라우팅.

| 태스크 | 호출 노드 | 환경변수 |
|---|---|---|
| `decision` | `dispatcher_node`, `ban_check_node` (문맥) | `MODEL_BACKEND_DECISION` |
| `search_query` | `generate_query_node` | `MODEL_BACKEND_SEARCH_QUERY` |
| `main_topic` | `topic_generation_node` | `MODEL_BACKEND_MAIN_TOPIC` |
| `negative_selection` | `check_main_topic_node` | `MODEL_BACKEND_NEGATIVE_SELECTION` |
| `edit` | `edit_node` (정상 경로) | `MODEL_BACKEND_EDIT` |
| `edit_fallback` | `edit_node` (fallback) | `MODEL_BACKEND_EDIT_FALLBACK` |
| `editor_delta` | `handle_editor_delta_request` | `MODEL_BACKEND_EDITOR_DELTA` |
| `flex_document` | `handle_flexible_document_task` | `MODEL_BACKEND_FLEX_DOCUMENT` |
| `html_render` | `response_node` (final_edit 경로) | `MODEL_BACKEND_HTML_RENDER` |
| `title` | `response_node` | `MODEL_BACKEND_TITLE` |
| `exception` | `analytics_node` | `MODEL_BACKEND_EXCEPTION` |
| `default_fast` | simple handlers (summary/qa/general) | `MODEL_BACKEND_DEFAULT_FAST` |
| `default_heavy` | (예약) | `MODEL_BACKEND_DEFAULT_HEAVY` |

**백엔드 지원**: `groq` / `gemini` / `openai` / `anthropic` / `internal` (폴백)

**시각화 힌트**: 각 노드의 LLM 호출에 모델 라벨을 붙이면 디버깅에 유용.

---

## 8. 외부 의존성 매핑

| 외부 시스템 | 호출 노드 | 목적 |
|---|---|---|
| **Redis** (Checkpointer) | 모든 노드 (자동) | 상태 영속화 |
| **Redis** (문서 저장소) | `light_weight_llm_node` | 원본 문서 저장/조회 |
| **MariaDB** (간접) | `ban_word_list`/`team_rule`은 백엔드에서 state로 주입 | 팀장 설정 |
| **VectorDB** | `context_analysis_node` | 스타일 가이드 검색 |
| **Embedding** (sentence-transformers) | `first_query_direction_check_node` | 쿼리/문서 임베딩 |
| **Google Custom Search** | `parallel_search_node` | 웹 검색 |
| **Naver Search API** | `parallel_search_node` | 웹 검색 |
| **Jina Reader** | `parallel_search_node` | URL → 텍스트 |
| **Jina Reranker v3** | `parallel_search_node` | 검색 결과 재정렬 |

---

## 9. 전체 의사결정 트리 (Top-level)

```mermaid
flowchart TB
    user([사용자 입력])
    user --> fast{L0.1 키워드<br/>빠른 매칭}
    fast -->|팀장 스타일 12패턴| ALS[L3 APPLY_LEADER_STYLE]
    fast -->|인사/감사| GC[L3 GENERAL_CHAT]
    fast -->|분석/주제/부정문| WF[L1 WORKFLOW]
    fast -->|요약/수정/추가/검색| FD[L3 FLEX_DOCUMENT]
    fast -->|매칭 실패| llm_clf{L0.2 LLM<br/>분류기}

    llm_clf -->|SUMMARY| SUM[L3 handle_summary]
    llm_clf -->|QA| QA[L3 handle_qa]
    llm_clf -->|MAIN_TOPIC| WF
    llm_clf -->|NEGATIVE_SELECTION| WF
    llm_clf -->|EDIT_DOCUMENT| WF
    llm_clf -->|EXCEPTION| WF
    llm_clf -->|FLEX_DOCUMENT| FD
    llm_clf -->|GENERAL_CHAT| GC
    llm_clf -->|APPLY_LEADER_STYLE| ALS

    WF --> mainGraph[L1 메인 LangGraph<br/>filtering → direction → style_intent<br/>→ light_weight → dispatcher]

    mainGraph --> d{dispatcher<br/>라우터}
    d -->|MAIN_TOPIC| mt[[L2.1 selection_main_topic]]
    d -->|NEGATIVE_SELECTION| ns[[L2.2 negative_selection]]
    d -->|EDIT_DOCUMENT| ed[[L2.3 edit_sub_graph]]
    d -->|EXCEPTION| ex[[L2.4 exception]]
    d -->|RESPONSE| rn[response_node]

    mt --> d
    ns --> d
    ed --> d
    ex -.->|RESTART/EDIT/GENERAL| d

    rn --> bc[L4 ban_check<br/>금칙어 마스킹]
    ALS --> bc
    GC --> bc
    FD --> bc
    SUM --> bc
    QA --> bc

    bc --> done([응답])
```

---

## 10. 최근 변경 컨텍스트 (commit `d1ad16a`, 2026-05-28)

**제목**: "메인 LangGraph 플로우와 자유 문서 작업을 분리"

**핵심**: L0(라우팅 게이트) 도입. 이전에는 모든 첫 쿼리가 L1 LangGraph로 직행 → dispatcher LLM이 분류 → 잘못 분류 시 자유 작업(요약/수정)도 무거운 워크플로우를 탔음.

**변경 후**:
- 키워드 매칭으로 명백한 자유 작업은 simple handler 직행
- LangGraph는 **구조화된 다단계 분석(주제→부정문→편집)에만** 사용
- `_LEADER_STYLE_KEYWORDS` 12개 패턴으로 팀장 스타일 즉시 분기
- `handle_apply_leader_style`, `handle_flexible_document_task` 신규

**시각화 시 강조 포인트**: L0의 "키워드 매칭 → simple vs workflow" 분기가 가장 중요한 의사결정 지점. 사용자한테 이걸 보여줘야 함.

---

## 11. 시각화 디자인 가이드 (참고)

이 맵을 Claude 디자인으로 시각화할 때 고려하면 좋은 것들:

1. **레이어 구조 강조** — L0~L4를 가로 또는 세로 레인으로 분리 (swim lane)
2. **노드 분류 색상** — §2.1의 색상 범례(🟦🟪🟧🟥🟫⬜) 일관 적용
3. **재진입 표시** — `dispatcher` 노드가 서브그래프 결과를 받아 재진입하는 흐름(루프)을 명확히
4. **분기 라벨** — 조건부 엣지에 라우터 함수 이름(`dispatcher_router`, `exception_route`) 표기
5. **외부 시스템 도식** — 우측에 외부 의존성(Redis, VectorDB, Search APIs, LLM)을 별도 박스로
6. **모델 라우팅** — 각 LLM 노드에 태스크 이름(`decision`, `main_topic` 등) 라벨
7. **정책 게이트 시각화** — `filtering`, `direction_check`, `ban_check` 세 정책 노드는 동일한 시각 언어(자물쇠/방패 아이콘)로 통일

**색상 팔레트 제안**:
- 정책: `#3B82F6` (파랑)
- I/O: `#A855F7` (보라)
- LLM: `#F97316` (주황)
- 서브그래프: `#EF4444` (빨강)
- 변환: `#92400E` (갈색)
- 흐름 화살표: 일반 `#6B7280`, 재진입 `#10B981` (초록)
