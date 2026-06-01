# SHOW-GY 통합 챗봇 — 기술백서

> show-gy AI 챗봇이 **chat-first LLM tool-calling agent** 로 통합된 후의 전체 아키텍처·노드·함수·정책 상세.
> Claude design 시각화 + 캡스톤 발표 자료용 단일 출처.

- **브랜치**: `test/final` / `temp/530`
- **AI 모델**: Anthropic Claude **Haiku 4.5** (dispatcher) + 도구별 다양 (Anthropic/Gemini/Groq/OpenAI 라우팅)
- **그래프 엔진**: LangGraph 0.4+ (StateGraph, ToolNode, InjectedState, Command, AsyncRedisSaver)
- **이전 구조 대비**: 5개 그래프 + L0 키워드 라우팅 + simple handlers 우회 → **단일 그래프 + 단일 dispatcher + 4개 활성 도구**

---

## 1. 한눈에 보는 구조

```
                       ┌───────────────────────────────────────┐
                       │  UNIFIED LangGraph (Chat-First)        │
                       └───────────────────────────────────────┘

  START
    │
    ▼
  ┌───────────┐     욕설/사전 금칙어 사전 차단
  │ filtering │     (rule_node.f_word_filter_node)
  └───────────┘
    │
    ▼
  ┌──────────────┐  키워드 + 임베딩 유사도 + f_word_check
  │ domain_guard │  → state.domain_in_scope (bool)
  └──────────────┘
    │
    ├── domain_in_scope=False ───────────────────────┐
    │                                                 │
    │ True                                            ▼
    ▼                                       ┌──────────────────┐
  ┌──────────────┐  팀장 스타일 의도 감지   │ unified_response │
  │ style_intent │  → state.style_directive │ _node_reject     │
  └──────────────┘                          │ (도메인 밖 메시지)│
    │                                       └──────────────────┘
    ▼                                                 │
  ┌────────────────────────┐                          │
  │ dispatcher_agent       │◀──┐                      │
  │  (LLM tool-calling)    │   │                      │
  │  Claude Haiku 4.5      │   │                      │
  └────────────────────────┘   │                      │
    │                          │                      │
    │ tool_calls != []         │ tool_node            │
    ▼                          │ → dispatcher 복귀    │
  ┌────────────┐               │                      │
  │ tool_node  │ ──────────────┘                      │
  │ (ToolNode) │                                      │
  └────────────┘                                      │
    │ Command(goto="unified_response_node")           │
    │                                                 │
    ▼                                                 │
  ┌──────────────────────┐                            │
  │ unified_response_    │◀───────────────────────────┘
  │ node                 │  (자유 대화 결과도 여기로)
  └──────────────────────┘
    │
    ▼
  ┌───────────┐  금칙어 마스킹 + 금칙 문맥 LLM 판정
  │ ban_check │  (rule_node.ban_check_node)
  └───────────┘
    │
    ▼
   END
```

**핵심 흐름 5종**:

1. **자유 대화** (대다수): `dispatcher_agent` 가 tool 없이 텍스트로 응답 → `unified_response_node` → `ban_check` → END
2. **직전 제안 적용**: dispatcher → `apply_last_suggestion_tool` (Command) → response_node → END
3. **팀장 정책 재작성**: dispatcher → `apply_leader_style_tool` (Command) → response_node → END
4. **변경 사항 요약**: dispatcher → `diff_summary_tool` (Command) → response_node → END
5. **도메인 밖 거절**: dispatcher → `reject_out_of_scope_tool` 또는 domain_guard 직접 차단 → response_node → END

---

## 2. 그래프 노드 카탈로그

| # | 노드명 | 함수 / 위치 | 종류 | 입력 | 출력 (State 갱신) |
|---|---|---|---|---|---|
| 1 | `filtering` | `f_word_filter_node` (`chatbot/nodes/rule_node.py:11`) | 🟦 정책 | `state.query` | `f_word_check: bool` |
| 2 | `domain_guard` | `domain_guard_node` (`chatbot/nodes/domain_guard_node.py:31`) | 🟦 정책 | `state.f_word_check`, `state.messages`, `state.query`, `state.document` | `domain_in_scope: bool` |
| 3 | `style_intent` | `style_intent_node` (`chatbot/nodes/rule_node.py:134`) | 🟦 정책 | `state.query`, `state.team_rule` | `apply_team_style: bool`, `style_directive: str` |
| 4 | `dispatcher_agent` | `dispatcher_agent` (`chatbot/agents/dispatcher_agent.py:240`) | 🟧 LLM | `state.messages` + 동적 system prompt | `messages: [AIMessage]`, `dispatcher_iterations++` |
| 5 | `tool_node` | `ToolNode(TOOLS)` (LangGraph prebuilt) | 🟥 도구 실행 | 가장 최근 AIMessage 의 tool_calls | `messages: [ToolMessage]` + Command.update |
| 6 | `unified_response_node` | `unified_response_node` (`chatbot/nodes/unified_response_node.py`) | 🟫 정리 | `state.response_type`, current_turn messages | `response_type`, `final_response` |
| 7 | `unified_response_node_reject` | 인라인 `_domain_reject_node` (`chatbot/workflows/unified_workflow.py:46`) | 🟫 정리 | (없음) | `response_type="exception"`, `final_response=거절 메시지` |
| 8 | `ban_check` | `ban_check_node` (`chatbot/nodes/rule_node.py:216`) | 🟦 정책 | `state.final_response`, `state.ban_word_list`, `state.ban_context` | `final_response (마스킹)`, `ban_violation` |

**색상 범례 (Claude design 시각화용)**:
- 🟦 **정책 (#3B82F6 파랑)**: filtering / domain_guard / style_intent / ban_check
- 🟧 **LLM (#F97316 주황)**: dispatcher_agent (= 단 1개 노드가 매 턴 LLM 호출)
- 🟥 **도구 실행 (#EF4444 빨강)**: tool_node
- 🟫 **정리 (#92400E 갈색)**: unified_response_node 계열

---

## 3. 노드 함수 상세

### 3.1 `f_word_filter_node`

**파일**: `chatbot/nodes/rule_node.py:11`

```python
async def f_word_filter_node(state: LangGraphState) -> dict:
    """욕설/사전 정의 금칙어 substring 매칭. 한 글자라도 적중하면 f_word_check=True."""
    text = (state.query or "") + " " + (state.document or "")
    matched = any(w in text for w in FORBIDDEN_WORDS)
    return {"f_word_check": matched}
```

- **종류**: 순수 로직 (LLM 없음)
- **외부 의존**: 정적 `FORBIDDEN_WORDS` 상수
- **다음 노드 영향**: `domain_guard` 가 `f_word_check=True` 면 `domain_in_scope=False` 로 강제

### 3.2 `domain_guard_node`

**파일**: `chatbot/nodes/domain_guard_node.py:31`

판정 우선순위 (5단계):

```python
async def domain_guard_node(state: LangGraphState) -> dict:
    # 0) 욕설 적중 → 즉시 차단
    if state.f_word_check:
        return {"domain_in_scope": False}

    # 1) 후속 턴 (messages 비어 있지 않음) → 자동 통과
    if state.messages:
        return {"domain_in_scope": True}

    # 2) 명시 도메인 키워드 (_DOMAIN_KEYWORDS 38개)
    if _has_domain_keyword(state.query):
        return {"domain_in_scope": True}

    # 3) 문서가 ≥100자 + 쿼리 ≥2자 → 관대 통과
    if state.document and len(state.document) >= _MIN_DOCUMENT_LENGTH \
       and state.query and len(state.query) >= _MIN_QUERY_LENGTH:
        return {"domain_in_scope": True}

    # 4) 그 외 차단
    return {"domain_in_scope": False}
```

**키워드 38개**: 문서, 보고서, 초안, 주제, 주제문, 부정문, 요약, 정리, 분석, 평가, 약점, 강점, 장점, 단점, 장단점, 보완, 개선, 한계, 리뷰, 수정, 고쳐, 다듬, 다시 써, 재작성, 추가, 삽입, 삭제, 지워, 톤, 어조, 스타일, 팀장, 팀 규칙, 적용, 반영, 너가 해, doc, document

### 3.3 `style_intent_node`

**파일**: `chatbot/nodes/rule_node.py:134`

```python
async def style_intent_node(state: LangGraphState) -> dict:
    if not _detect_style_intent(state.query):
        return {"apply_team_style": False, "style_directive": ""}
    directive = _build_style_directive(state.team_rule)
    return {"apply_team_style": True, "style_directive": directive}
```

- **패턴 (정규식)**: `팀장\s*님?\s*(의)?\s*스타일`, `리더\s*님?\s*(의)?\s*스타일`, `두괄식`, `미괄식`, `격식체`, `반격식`, `구어체`, `단문`, `중문`, `장문`, `팀\s*규칙` 등 12개
- **`_build_style_directive(team_rule)`**: 백엔드에서 받은 dict (`paragraph_structure`, `formality_level`, `sentence_length`, `response_format`) 를 자연어 가이드로 변환

### 3.4 `dispatcher_agent` ⭐

**파일**: `chatbot/agents/dispatcher_agent.py:240`

이 노드가 **통합 그래프의 뇌**. 매 턴 LLM 한 번 호출.

```python
MAX_DISPATCHER_ITER = 5
_DOC_MAX_CHARS = 7000

async def dispatcher_agent(state: LangGraphState) -> dict:
    is_first_iter = (state.dispatcher_iterations or 0) == 0
    query = (state.query or "").strip()

    # 명시 액션 키워드 게이트 — LLM 안 거치고 강제 도구 호출
    if is_first_iter and _matches_apply_keywords(query):
        return _force_call("apply_last_suggestion_tool", {"query": query}, state)

    history = _filter_for_dispatcher(state.messages or [])
    system = SystemMessage(content=_build_dispatcher_system(state))

    base_llm = get_chat_model("decision", temperature=0.7)
    llm = base_llm.bind_tools(TOOLS)
    ai_msg = await llm.ainvoke([system, *history])

    # Gemini-style empty fallback: bind_tools 없이 재시도
    if is_first_iter and not ai_msg.tool_calls and not (ai_msg.content or "").strip():
        ai_msg = await base_llm.ainvoke([system, *history])

    # 마크다운 시각 기호 제거 (별표 등) — 내용 보존
    if isinstance(ai_msg.content, str) and ai_msg.content:
        ai_msg = AIMessage(
            content=_strip_markdown_emphasis(ai_msg.content),
            tool_calls=ai_msg.tool_calls,
        )

    return {
        "messages": [ai_msg],
        "dispatcher_iterations": (state.dispatcher_iterations or 0) + 1,
    }
```

#### 3.4.1 시스템 프롬프트 빌드 (`_build_dispatcher_system`)

매 호출마다 state 에서 동적으로 빌드:

```
너는 SHOW-GY 문서 어시스턴트야. ...

[엄격한 도메인 가드]
잡담/외부정보/코딩은 reject_out_of_scope_tool 호출.

[현재 문서 본문]
{document_truncated_7000자}

[팀장 스타일 적용 지시]
{style_directive}  # style_intent_node 가 만든 가이드

[참고 문서 — 챗봇 입력창 첨부]
{input_docs_truncated_5000자}

[현재 사용자 선택 상태]
- 선택한 주제문 id / 본문
- 선택한 부정문 id

[기본 모드 — 자유 대화]
요약/평가/약점/QA/주제문 추출/부정문 분석/문장 수정 — 모두 직접 응답.

[명시적 액션 — 도구 호출]
1. apply_last_suggestion_tool — "그대로 적용해줘"
2. apply_leader_style_tool — "팀장 스타일로 점검·재작성"
3. diff_summary_tool — "방금 뭐 바꿨어?"
4. reject_out_of_scope_tool — 도메인 밖

[톤·길이 강제]
- 직전 패턴 따라가지 마라.
- 짧은 질문도 확장 해석 (최소 4-6문장).

[거짓 적용 응답 금지]
"추가했어요", "반영했어요" 같은 응답을 도구 호출 없이 절대 하지 마라.
```

#### 3.4.2 `_filter_for_dispatcher(messages)`

이전 턴의 `ToolMessage` 와 tool_calls 가 있는 `AIMessage` 를 prompt 에서 제거. OpenAI/Anthropic API 가 orphaned tool_calls 를 거절하는 것 방지.

```python
def _filter_for_dispatcher(messages):
    # 가장 최근 HumanMessage 이후 = 현재 턴
    # 그 이전 head 는 ToolMessage 와 tool_calls AIMessage 제거
    # head 최대 12개 (HumanMessage+AIMessage 페어 6턴)
```

#### 3.4.3 `_strip_markdown_emphasis(text)`

LLM 응답의 시각 기호만 제거 (내용 보존):

| 패턴 | 변환 |
|---|---|
| ` ```code``` ` | code (내용만) |
| `**bold**` / `__bold__` | bold |
| `*italic*` / `_italic_` | italic |
| `` `code` `` | code |
| `#`/`##` 줄머리 | (제거, 텍스트 유지) |
| `* item` 줄머리 | `- item` 으로 통일 |

#### 3.4.4 명시 액션 키워드 게이트

`_APPLY_KEYWORDS` (35+ 표현): 적용해줘 / 반영해줘 / 너가 해줘 / 그대로 적용 / 위 거 적용 / 추가해봐 / 써줘 / 고쳐줘 / 다듬어줘 / 꽂아줘 / 박아줘 / 넣어봐 / 만들어 추가 …

키워드 매칭이면 LLM 거치지 않고 `apply_last_suggestion_tool` 강제 호출:
```python
ai_msg = AIMessage(
    content="",
    tool_calls=[{"name": "apply_last_suggestion_tool", "args": {"query": query}, ...}],
)
```

### 3.5 `tool_node`

LangGraph prebuilt `ToolNode(TOOLS)`. 가장 최근 AIMessage 의 `tool_calls` 를 받아 등록된 도구를 실행. 도구가 `Command(update=..., goto=...)` 반환 시 그에 따라 상태 갱신 + 다음 노드 결정.

### 3.6 `unified_response_node`

**파일**: `chatbot/nodes/unified_response_node.py`

```python
async def unified_response_node(state: LangGraphState) -> dict:
    # 1) Command 가 response_type/final_response 를 이미 세팅했으면 그대로
    if state.response_type:
        return {"response_type": state.response_type,
                "final_response": state.final_response}

    # 2) 현재 턴 안 AIMessage (도구 호출 없이 자유 대화) → general_chat
    current_turn = _current_turn_messages(state.messages)
    for m in reversed(current_turn):
        if isinstance(m, AIMessage) and m.content and not m.tool_calls:
            return {"response_type": "general_chat",
                    "final_response": m.content.strip()}
        break

    # 3) 현재 턴 ToolMessage fallback (Gemini 후속 응답 못 만든 경우)
    for m in reversed(current_turn):
        if isinstance(m, ToolMessage) and m.content:
            response_type = _TOOL_RESPONSE_TYPE.get(m.name, "flex_document")
            return {"response_type": response_type,
                    "final_response": m.content.strip()}
        break

    # 4) fallback
    return {"response_type": "general_chat",
            "final_response": "응답을 생성하지 못했습니다."}
```

핵심: **현재 턴만** 본다 (가장 최근 HumanMessage 이후). 이전 턴 ToolMessage 가 새 응답 자리를 가로채는 버그 방지.

### 3.7 `ban_check_node`

**파일**: `chatbot/nodes/rule_node.py:216`

응답 직전 마스킹:
1. `state.ban_word_list` 정확한 substring → 같은 길이 `*` 치환
2. `state.ban_context` (자연어 패턴) → `decision` 모델로 LLM 판정 → 매칭 시 final_response 마스킹

**현재 한계**: `state.revised_document` (apply 도구가 만든 본문) 는 검사 안 함. final_response 만 검사. → 본문 적용 시 금칙 우회 가능성 (별도 PR 에서 fix 예정).

---

## 4. State 스키마 (`LangGraphState`)

**파일**: `chatbot/states/state.py:14-72`

### 4.1 입력 (사용자/백엔드가 채우는)

| 필드 | 타입 | 의미 |
|---|---|---|
| `query` | str | 현재 턴 사용자 입력 |
| `document` | str | 현재 Quill 본문 (HTML) |
| `html_list` | list[dict] | 파싱된 문서 트리 (deprecated sub-graph 용) |
| `delta_document` | (request 단) | Quill Delta `{ops: [...]}` |
| `action` | str | first / selection_main_topic / selection_negative_topic / edit_document |
| `selected_topic_id` | str | 사용자가 선택한 주제문 id (deprecated 흐름) |
| `selected_negative_id` | str | "1,3,5" 형식 (deprecated 흐름) |
| `style_profile` | str | 팀장 누적 스타일 가이드 (DB) |
| `team_rule` | dict | 팀장 명시 규칙 (paragraph_structure / formality_level / sentence_length / response_format) |
| `ban_word_list` | list[str] | 팀장 금칙어 |
| `ban_context` | Any | 팀장 금칙 문맥 |
| `input_docs` | str | 챗봇 첨부 PDF 추출 텍스트 |
| `input_docs_check` | bool | 첨부 여부 |

### 4.2 그래프 내부 / 노드가 갱신하는

| 필드 | 갱신 노드 | 의미 |
|---|---|---|
| `f_word_check` | filtering | 욕설 적중 |
| `domain_in_scope` | domain_guard | 도메인 내 여부 |
| `apply_team_style` | style_intent | 팀장 스타일 적용 의도 |
| `style_directive` | style_intent | 자연어 스타일 가이드 |
| `messages` | dispatcher / tool_node (add_messages reducer 자동 누적) | 대화 히스토리 |
| `dispatcher_iterations` | dispatcher_agent | agent loop 카운터 (max=5) |
| `response_type` | tool / unified_response_node | apply_document / flex_document / general_chat / exception / ... |
| `final_response` | tool / unified_response_node | 채팅창 표시 텍스트 또는 dict |
| `revised_document` | apply_last_suggestion / apply_leader_style | Quill 본문 통째 교체용 |
| `previous_document` | apply 도구 | apply 직전 본문 백업 (diff_summary 용) |
| `ban_violation` | ban_check | 마스킹 결과 |

### 4.3 deprecated / 미사용

`iteration_count`, `extract_topic`, `selection_bool`, `selection`, `exception_next_action`, `main_topic`, `redis_original_key`, `last_hash` — 기존 sub-graph 흐름 잔존. 코드 제거 X.

---

## 5. 도구 카탈로그

**파일**: `chatbot/agents/tools/__init__.py`

### 5.1 활성 도구 4개 (TOOLS 리스트)

| 도구 | 파일 | 입력 | 출력 (Command) |
|---|---|---|---|
| `apply_last_suggestion_tool` | `apply_last_suggestion_tool.py` | query, state | response_type=apply_document, final_response=explain, revised_document=마크다운, previous_document=현재 본문 |
| `apply_leader_style_tool` | `apply_leader_style_tool.py` | state (5가지 정책 동시) | response_type=apply_document, revised_document=재작성, previous_document=현재 본문 |
| `diff_summary_tool` | `diff_summary_tool.py` | state | response_type=flex_document, final_response=변경 사항 요약 텍스트 |
| `reject_out_of_scope_tool` | `reject_out_of_scope_tool.py` | reason | response_type=exception, final_response=거절 메시지 |

### 5.2 미사용 (모듈 로드만 유지, TOOLS 미포함)

| 도구 | 위치 | 이유 |
|---|---|---|
| `flex_document_tool` | `chatbot/agents/tools/flex_document_tool.py` | chat-first 결정 — dispatcher 가 자유 대화로 직접 처리 |
| `qa_tool` | `qa_tool.py` | 동일 |
| `summary_tool` | `summary_tool.py` | 동일 |

### 5.3 Deprecated (`tools/deprecated/`)

| 도구 | 원래 역할 | 대체 |
|---|---|---|
| `generate_topics_tool` | 주제문 5개 추출 (Google CSE + Naver + Jina + LLM) | dispatcher 자유 대화로 주제 분석 |
| `find_negatives_tool` | 부정문 선정 | dispatcher 자유 대화로 안 맞는 문장 분석 |
| `edit_negatives_tool` | 부정문 편집 | dispatcher 자유 대화로 편집 제안 + apply_last_suggestion 으로 본문 반영 |

복귀 방법: `deprecated/<tool>.py` 를 다시 `tools/` 직속으로 옮기고 `__init__.py` 의 TOOLS 리스트에 추가 + `dispatcher_agent.py` system prompt 와 키워드 게이트 복원.

### 5.4 각 도구의 핸들러 매핑

| 도구 | 호출하는 핸들러 |
|---|---|
| `apply_last_suggestion_tool` | `simple_handlers.handle_apply_last_suggestion` (revised + explain 2회 LLM) |
| `apply_leader_style_tool` | `simple_handlers.handle_apply_leader_style_revise` (5가지 정책 통합 1회 LLM) |
| `diff_summary_tool` | `simple_handlers.handle_diff_summary` (BEFORE/AFTER 비교 1회 LLM) |
| `reject_out_of_scope_tool` | 정적 메시지 (LLM 없음) |
| flex_document_tool (미사용) | `simple_handlers.handle_flexible_document_task` |
| qa_tool (미사용) | `simple_handlers.handle_qa` |
| summary_tool (미사용) | `simple_handlers.handle_summary` |

---

## 6. 핸들러 (`chatbot/handlers/simple_handlers.py`)

LLM 호출의 실질 단위. 도구들이 thin wrapper 로 호출.

### 6.1 활성 핸들러

#### `handle_apply_last_suggestion(query, document, history)`

- LLM x 2회:
  1. `apply_last_prompt` + `flex_document` 모델 (temperature=0.1) → revised 전체 마크다운
  2. `apply_last_explain_prompt` + `flex_document` 모델 (temperature=0.2) → explain 1-3문장
- 가드:
  - history 비어있으면 "직전 제안 없음" exception
  - revised 가 원본과 같으면 "적용할 위치 없음" exception
- 반환: `{response_type: "apply_document", data: {final_response: explain, revised_document: revised}}`

#### `handle_apply_leader_style_revise(query, document, style_profile, style_directive, ban_context, ban_word_list, team_rule)`

- LLM x 1회: `apply_leader_style_revise_prompt` + `flex_document` 모델 (temperature=0.1)
- 5개 정책을 한 prompt 에 통합 박음:
  ```
  1. 팀장 누적 스타일 (style_profile)
  2. 팀장 명시 규칙 (team_rule → 한국어 라벨 변환)
  3. style_directive (style_intent_node 생성)
  4. 팀장 금칙 문맥 (ban_context) — 사전 회피
  5. 금지 단어 (ban_word_list) — 절대 사용 금지
  ```
- 모든 정책이 비어있으면 exception ("정책 없음")
- 반환: `{response_type: "apply_document", data: {final_response: 안내, revised_document: 마크다운}}`

#### `handle_diff_summary(previous_document, current_document)`

- LLM x 1회: `diff_summary_prompt` + `flex_document` 모델 (temperature=0.2)
- previous 와 current 비교, 5-8문장 또는 3-6 불릿로 요약:
  - 새로 추가된 섹션/문단/문장
  - 삭제된 내용
  - 톤/스타일 변화
  - 구조 변화
- 둘이 같으면 "큰 변경 없어요"
- 반환: `{response_type: "flex_document", data: {final_response: 요약 텍스트}}`

### 6.2 미사용 핸들러 (기존 보존)

- `handle_summary(query, document)` — fast_model x 1
- `handle_qa(query, document)` — fast_model x 2 (검증 + 답변)
- `handle_general_chat(query)` — fast_model x 2 (검증 + 응답)
- `handle_flexible_document_task(query, document, history)` — `flex_document` 모델 x 1
- `handle_apply_leader_style(query, document, style_profile)` — fast_model x 1 (surgical edit 버전, final_edit response_type)
- `classify_intent(query)` — fast_model x 1 (L0 분류기, 통합 그래프에서 미사용)

### 6.3 유틸리티

- `slice_recent_messages(messages, max_turns=6, max_chars=3000)` — 슬라이딩 윈도우
- `_truncate_doc(text, max_chars)` — 7000자 truncate (안전 마진)
- `_format_team_rule(dict)` — paragraph_structure → "단락 구조" 같은 한국어 라벨 변환
- `_format_ban_context(value)` — str/list/dict 어떤 형태든 자연어로
- `_strip_markdown_emphasis(text)` — dispatcher 응답 후처리

---

## 7. 정책 다층 (Domain Guard 5층)

show-gy 가 잡담 챗봇이 되지 않게 하는 다중 방어:

| 층 | 위치 | 역할 |
|---|---|---|
| 1 | `filtering` 노드 | 욕설/사전 정의 금칙어 substring 차단 |
| 2 | `domain_guard` 노드 | 후속 턴 자동 통과 + 명시 키워드 + 문서 길이 검증 |
| 3 | `dispatcher_agent` system prompt | "잡담/외부정보/코딩은 reject_out_of_scope_tool 호출" 명시 + 거짓 응답 금지 |
| 4 | 각 도구의 `document` 의무 검사 | 빈 문서면 도구가 거절 응답 |
| 5 | `ban_check` 노드 | 응답 직전 금칙어/문맥 마스킹 |

---

## 8. 응답 계약 (response_type → frontend 매핑)

frontend `chatbot.parsers.ts` 가 분기 처리:

| response_type | 어디서 세팅 | 채팅창 표시 | 부가 행동 |
|---|---|---|---|
| `general_chat` | dispatcher 자유 대화 (도구 0회) | content = AIMessage.content | (없음) |
| `apply_document` | apply_last / apply_leader 도구 | content = explain (final_response) | `data.revised_document` → frontend Center.handleApplyDocument → Quill `applyMarkdown` 통째 적용. apply 도구가 `previous_document` 백업 |
| `flex_document` | dispatcher 도구 미호출 + ToolMessage 폴백, `diff_summary_tool` | content = 자유 텍스트 | (없음) |
| `exception` | reject_out_of_scope / domain_guard reject / 도구 가드 실패 | content = 거절/안내 메시지 | (없음) |
| `selection_main_topic` (deprecated) | generate_topics_tool | content = 안내 텍스트 | `data.final_response` = 주제 카드 리스트, frontend selections UI |
| `selection_negative_sentence` / `negative_selection` (deprecated) | find_negatives_tool | content = "N개 있어요" / "없어요" | `data.negative_sentence_list` 등 부정문 카드 |
| `final_edit` (deprecated) | edit_negatives_tool / 옛 apply_leader_style 직접 호출 | content = "편집 완료" | `data.edited_sentences`, `data.removed_sentences` — frontend surgical edit |
| `apply_leader_style` (deprecated) | 옛 apply_leader_style_tool 직접 응답 | content = explain | `data.edited_sentences`, `data.format_hints`, `data.pdf_style_hint` |
| `qa` / `summary` (미사용 도구의 응답 타입) | qa_tool / summary_tool | content = 텍스트 | (없음) |

---

## 9. messages 누적/필터 정책

- LangGraph 의 `add_messages` reducer 가 HumanMessage / AIMessage / ToolMessage 자동 누적
- AsyncRedisSaver (redis-stack 6380) 가 thread_id 단위로 영속화
- **dispatcher 입력 시**: `_filter_for_dispatcher` 로 이전 턴 ToolMessage + tool_calls AIMessage 제거 (orphaned tool_calls 방지)
- **현재 턴 안 ToolMessage 는 보존** — Anthropic/OpenAI API 가 AIMessage(tool_calls)와 짝지어야 받음
- **head 슬라이딩**: 12개 (HumanMessage+AIMessage 6턴) + 현재 턴
- **unified_response_node 입력 시**: `_current_turn_messages` 로 현재 턴만 격리 — 이전 턴 ToolMessage 가 새 응답 자리 가로채는 버그 방지

---

## 10. 외부 의존성

| 시스템 | 호출처 | 목적 |
|---|---|---|
| **Anthropic Claude Haiku 4.5** | dispatcher (decision task) | 매 턴 라우팅 + 자유 대화 |
| **Gemini / Anthropic 등** | 도구별 핸들러 (`flex_document`, `default_fast`) | revise/explain/diff/요약/QA |
| **AsyncRedisSaver (redis-stack:6380)** | LangGraph checkpointer | thread state 영속화 |
| **Redis (light_weight_llm용)** | deprecated 흐름의 sub_graph | 문서 트리 저장 |
| **MariaDB** | backend → AI 전달 (state 안) | 팀장 설정 (`ApproverPreference`) — style_profile / team_rule / ban_* |
| **임베딩 모델 (sentence-transformers)** | `domain_guard` (옵션) | 쿼리/문서 유사도 |
| **PyMuPDF** | backend `/chatbot/extract-attachment` | 첨부 PDF 텍스트 추출 |

---

## 11. backend ↔ AI ↔ frontend 데이터 흐름

```
[Frontend (Quill)]
  사용자 발화 + 첨부 PDF (선택)
       │
       ▼
[Backend (FastAPI 7001)]
  POST /api/v1/chatbot/call/chatbot/{document_id}
  ├─ hydrate_request_context: DB 에서 style_profile / team_rule /
  │                          ban_word_list / ban_context 자동 주입
  ├─ POST /chatbot/extract-attachment: PDF → text → input_docs
  └─ request_llm → ChatbotCallRequest 직렬화 → AI HTTP
       │
       ▼
[AI (FastAPI 8001)]
  POST /api/v1/chatbot/request
  ├─ chatbot_request: initial_state 구성
  │   (query, document, html_list, action, style_profile, team_rule,
  │    ban_*, input_docs, dispatcher_iterations=0, ...)
  ├─ unified_workflow.app.ainvoke(initial_state, config)
  │   ├─ filtering → domain_guard → style_intent
  │   ├─ dispatcher_agent ⇌ tool_node
  │   ├─ unified_response_node
  │   └─ ban_check
  └─ LLMResponse 반환 (status, response_type, data, title)
       │
       ▼
[Backend serialize_llm_data]
  ├─ response_type 정규화 (selection_negative_sentence → negative_selection)
  ├─ apply_document 분기: {final_response: explain, revised_document: 마크다운}
  ├─ final_edit 분기: surgical edit hints
  └─ Redis chat_log 저장 (history 영속화)
       │
       ▼
[Frontend chatbot.parsers.ts]
  parseResponseToMessage(response):
   ├─ apply_document → ChatMessage(content=explain) + Center.handleApplyDocument(revised)
   ├─ general_chat / flex_document → ChatMessage(content=text)
   ├─ selection_* → ChatMessage(selections=cards)
   └─ negative_selection → ChatMessage(negatives=cards or "없어요" 메시지)
```

---

## 12. 디버그 로깅

운영 가시성용. WARNING 레벨이라 무조건 stdout:

| 로그 라인 | 어디서 | 정보 |
|---|---|---|
| `[DISPATCHER-DEBUG] iter=N bind_tools tool_calls=[...] content_len=X preview='...'` | `dispatcher_agent` | LLM 응답 형태 |
| `[DISPATCHER-DEBUG] 빈 응답 → bind_tools 없이 retry` | dispatcher 재시도 시 | Gemini empty fallback |
| `[APPLY-TOOL-DEBUG] query='...' doc_len=N history_len=M response_type=... revised_len=R revised_preview='...'` | `apply_last_suggestion_tool` | apply 본문 생성 확인 |
| `[LEADER-STYLE-DEBUG] doc_len=N style_profile_len=M team_rule={...} ban_word_count=W ban_context='...' revised_len=R` | `apply_leader_style_tool` | 5개 정책 통합 확인 |
| `[DIFF-SUMMARY-DEBUG] previous_len=N current_len=M text_len=T` | `diff_summary_tool` | 비교 입출력 |
| `[GENERATE-TOPICS-DEBUG] html_list_len=N redis_key='...' style_directive_len=M` | (deprecated) generate_topics_tool | sub-graph 입력 확인 |
| `[chatbot] 요청 진입 / 응답 완료 response_type=...` | `sevice.py:chatbot_request` | 요청 lifecycle |

```bash
tail -50 /tmp/showgy-ai.log | grep -E "DISPATCHER|APPLY|LEADER|DIFF"
```

---

## 13. 시연 시나리오 (캡스톤 데모용)

각 시나리오는 한 번씩 돌려보면 통합 그래프의 모든 흐름이 검증됨.

| # | 사용자 발화 | 기대 도구 | 기대 효과 |
|---|---|---|---|
| 1 | "이 문서 보완할 부분 알려줘" | (없음, 자유 대화) | dispatcher 가 평가 텍스트 응답 |
| 2 | "그대로 적용해줘" | `apply_last_suggestion_tool` (키워드 게이트) | Quill 본문 통째 교체. previous_document 백업 |
| 3 | "방금 뭐 바꿨어?" | `diff_summary_tool` | BEFORE/AFTER 비교 요약 |
| 4 | "팀장 스타일로 점검해서 바꿔줘" | `apply_leader_style_tool` | 5가지 정책 통합 → 본문 재작성 |
| 5 | "주제문 5개 추출해줘" | (없음, 자유 대화) | dispatcher 가 직접 5개 주제 텍스트 응답 (검색 API X) |
| 6 | "오늘 날씨 알려줘" | `reject_out_of_scope_tool` | 도메인 밖 거절 |
| 7 | (첨부 PDF) + "이거 참고해서 보완 제안" | (자유 대화, input_docs 활용) | dispatcher 가 첨부 + 본문 둘 다 보고 제안 |
| 8 | "그대로 적용해줘" (위 7 후속) | `apply_last_suggestion_tool` | 첨부 기반 보완안을 본문에 적용 |

---

## 14. 시각화 디자인 가이드 (Claude design 시각화용)

### 14.1 색상 팔레트

| 카테고리 | 색 | Hex |
|---|---|---|
| 정책 노드 (filtering / domain_guard / style_intent / ban_check) | 파랑 | `#3B82F6` |
| LLM 노드 (dispatcher_agent) | 주황 | `#F97316` |
| 도구 실행 (tool_node) | 빨강 | `#EF4444` |
| 정리 노드 (unified_response_node 계열) | 갈색 | `#92400E` |
| 도구 활성 (4개) | 진한 보라 | `#7C3AED` |
| 도구 미사용 / Deprecated | 옅은 회색 | `#9CA3AF` |
| 흐름 화살표 (정상) | 회색 | `#6B7280` |
| 흐름 화살표 (재진입 / Command goto) | 초록 | `#10B981` |
| 정책 게이트 화살표 (차단) | 빨강 | `#DC2626` |

### 14.2 레이어 구조 (Swim lane)

위에서 아래로 5층 레인:

1. **L0 외부 진입** — frontend 발화 / 첨부 / 사용자 선택 액션
2. **L1 backend (7001)** — hydrate_request_context / extract-attachment
3. **L2 AI 정책 노드** — filtering / domain_guard / style_intent (파랑)
4. **L3 AI 에이전트 루프** — dispatcher_agent ⇌ tool_node (주황 + 빨강)
5. **L4 AI 정리 + 정책** — unified_response_node / ban_check (갈색 + 파랑)
6. **L5 응답 송출** — backend serialize_llm_data → frontend parser

### 14.3 강조 포인트 (사용자에게 보여줄 핵심 인사이트)

- ⭐ **chat-first** — dispatcher 가 자유 대화로 대부분 처리. 도구는 명시 액션만.
- ⭐ **5층 도메인 가드** — show-gy 정체성 강제력
- ⭐ **Command(goto=...) 패턴** — 사용자 선택 도구가 dispatcher 우회해서 즉시 response 로
- ⭐ **previous_document 백업** — apply 후 diff_summary 가능
- ⭐ **모델 라우팅** — dispatcher 만 Anthropic Haiku, 나머지는 env 기반 (Gemini/Groq/OpenAI)
- ⭐ **deprecated 코드 보존** — 룰베이스 LangGraph 흐름은 복귀 가능 형태로 분리 보관

---

## 15. 의사 결정 기록 (Architectural Decisions)

| 결정 | 시점 | 이유 |
|---|---|---|
| 5개 그래프 → 단일 통합 그래프 | 2026-05-30 | 분기 로직 분산, messages 누적 불일치, 새 의도 추가 어려움 |
| Custom StateGraph (ReAct prebuilt 아님) | 2026-05-30 | 정책 노드 유지 + 사용자 선택 multi-step UX (deprecated 흐름) 호환 |
| 도구 안에서 기존 sub-graph 재사용 (도구 안 ainvoke) | 2026-05-30 | 작업량 최소화 + 코드 폐기 안 함 |
| dispatcher 모델: Gemini → Anthropic Haiku 4.5 | 2026-05-30 | Gemini bind_tools 신뢰성 부족 (empty 응답 빈도) |
| chat-first 전환 (도구 ↓) | 2026-05-30 | "Claude/ChatGPT 같은 자유 대화" 사용자 요구 |
| 룰베이스 도구 deprecated 분리 | 2026-05-30 | 자유 대화로 동일 분석 가능 — 도구 카탈로그 슬림화. 단 코드 보존 (복귀 가능) |
| `apply_document` 응답 계약 (final_response=explain, revised_document=별도 필드) | 2026-05-30 | backend chat_log 직렬화가 final_response 를 str 로 가정 — dict 면 raw repr 저장됨 |
| `previous_document` state 필드 추가 | 2026-05-30 | diff_summary 가능하게 |
| 명시 액션 키워드 게이트 (`_APPLY_KEYWORDS`) | 2026-05-30 | LLM 이 "추가했어요" 환각 거짓 응답 방지. 명시 의도 보장 |
| 응답 후처리 `_strip_markdown_emphasis` | 2026-05-30 | 채팅 UI 가 마크다운 미렌더링. 별표 노출 방지. 내용 자체는 보존 |

---

## 16. 한계 / 미해결

- **`ban_check` 가 `revised_document` 미검사** — apply 도구가 만든 본문에 금칙어 들어가도 안 막힘. 다음 PR 에서 fix 필요
- **dispatcher LLM 호출 비용** — 매 턴 Anthropic Haiku 1회 (+ 도구 호출 시 추가 LLM)
- **응답 시간** — apply 도구는 LLM 2회 (revised + explain) — 보완 본문 길수록 누적
- **AsyncRedisSaver 의존** — redis-stack 가 떠 있어야 영속화. 일반 redis 면 MemorySaver fallback (재시작 시 thread state 휘발)
- **deprecated 코드 의존성 잔존** — `chatbot/workflows/sub_*.py` 가 import 되지 않은 채 남아있음. 향후 PR 에서 정리 가능
- **frontend `team_rule` UI 미지원** — backend 까지 흐름은 연결됐지만 사용자가 어드민 UI 에서 두괄식/미괄식 등 변경하는 인터페이스는 별도 필요 (현재는 SQL 로 직접 변경)

---

## 17. 파일 인덱스 (전체)

```
chatbot/
├── states/state.py                            # LangGraphState (모든 필드 정의)
├── workflows/
│   ├── unified_workflow.py                    # 메인 그래프 컴파일 ⭐
│   ├── workflow.py                            # (deprecated 보존) 기존 5층 그래프
│   ├── sub_*_workflow.py x 4                  # (deprecated 보존) 기존 sub-graph
│   ├── redis_saver_config.py                  # AsyncRedisSaver (redis-stack:6380)
│   └── local_memory_saver_config.py           # MemorySaver fallback
├── nodes/
│   ├── domain_guard_node.py                   # ⭐ 신규 — 도메인 가드 2층
│   ├── unified_response_node.py               # ⭐ 신규 — 응답 정리
│   ├── rule_node.py                           # filtering / style_intent / ban_check
│   ├── node.py                                # (deprecated) light_weight / dispatcher_node / response_node
│   ├── route.py                               # (deprecated) 기존 dispatcher_router
│   ├── state_exchange_node.py                 # (deprecated) sub-graph 진입 전 state 변환
│   └── sub_*_node.py x 4                      # (deprecated) sub-graph 내부 노드
├── agents/
│   ├── dispatcher_agent.py                    # ⭐ 신규 — LLM tool-calling agent
│   └── tools/
│       ├── __init__.py                        # TOOLS 카탈로그 (활성 4개)
│       ├── apply_last_suggestion_tool.py      # ⭐
│       ├── apply_leader_style_tool.py         # ⭐ 5개 정책 통합
│       ├── diff_summary_tool.py               # ⭐ 신규 — 변경 사항 요약
│       ├── reject_out_of_scope_tool.py        # ⭐
│       ├── flex_document_tool.py              # 미사용 보존 (chat-first 이전 흔적)
│       ├── qa_tool.py                         # 미사용 보존
│       ├── summary_tool.py                    # 미사용 보존
│       └── deprecated/
│           ├── generate_topics_tool.py        # 룰베이스 흐름 진입 도구
│           ├── find_negatives_tool.py
│           └── edit_negatives_tool.py
├── handlers/
│   └── simple_handlers.py                     # 도구의 thin wrapper 가 호출하는 핵심 핸들러들
├── config/
│   ├── model_router.py                        # 태스크 → 백엔드 → 모델 라우팅 (Anthropic/Gemini/Groq/OpenAI)
│   └── llm.py                                 # heavy_model / fast_model 인스턴스
├── sevice.py                                  # FastAPI endpoint 진입점 (chatbot_request, chatbot_editor_request)
└── states/
    └── state.py                               # 위 참조
```

---

## 18. 검증 명령

```bash
# AI 서버 헬스
curl -sf http://127.0.0.1:8001/docs

# TOOLS 카탈로그
source venv/bin/activate && python -c "
from chatbot.agents.tools import TOOLS
for t in TOOLS: print(t.name)
"

# 그래프 노드 확인
python -c "
from chatbot.workflows.unified_workflow import app
print(sorted(app.get_graph().nodes.keys()))
"

# 최근 로그
tail -80 /tmp/showgy-ai.log | grep -E "DISPATCHER|APPLY|LEADER|DIFF|chatbot"

# 단위 테스트
pytest test/test_state_unified.py test/test_domain_guard_node.py \
       test/test_unified_response_node.py test/test_dispatcher_agent.py \
       test/test_unified_workflow_compile.py -v
```

---

**문서 끝.** 이 한 문서로 Claude design 시각화 + 캡스톤 발표 + 신규 개발자 온보딩까지 커버됩니다. 시각화에는 §14 색상 팔레트와 §1 그래프 다이어그램이 가장 유용합니다.
