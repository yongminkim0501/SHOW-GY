# 통합 LangGraph 설계 — show-gy AI 챗봇

- **상태**: 설계 승인 대기
- **브랜치**: `temp/530`
- **작성일**: 2026-05-30

---

## 1. 동기

현재 show-gy AI 챗봇은 사용자 입력을 처리하기 위해 **다층 라우팅 + 5개 그래프 + simple handlers**를 거친다 ([LANGGRAPH_MAP.md](../../../LANGGRAPH_MAP.md) 참고).

- **L0 라우팅 게이트**: 키워드 매칭 + LLM 분류기 (`sevice.py:chatbot_request`)
- **L1 메인 LangGraph**: 주제문 → 부정문 → 편집 (룰 베이스)
- **L2 sub-graphs**: 4개 (selection_main_topic, negative_selection, edit, exception)
- **L3 simple handlers**: summary, qa, general_chat, apply_leader_style, flex_document, apply_last_suggestion
- **L4 ban_check**: 응답 직전 마스킹

### 문제

1. **자유 발화 흡수 실패** — "분석해줘"가 메인 워크플로우로 잘못 가서 Google CSE/Naver/Jina까지 호출해 수십 초 대기 (실제 발생 사례, 2026-05-30 로그).
2. **흐름 연속성 결여** — simple handler 경로가 LangGraph state.messages 와 분리되어, 대화 맥락 누적이 수동(`_append_simple_history`)이고 부서지기 쉬움 (`Ambiguous update` 버그도 그 흔적).
3. **메인 워크플로우의 좁은 효용** — "주제문 선정"이라는 학술 라벨이지만 결과물은 부정문 표시 + 일부 수정 제안에 머무름. 사용자가 기대하는 고차 평가(약점/한계/보완점)는 처리 못 함.
4. **확장의 어려움** — 새 의도 하나 추가하려면 L0 키워드 + LLM 분류기 카테고리 + sub-graph 라우팅 모두 손봐야 함.

### 해결 방향

모든 흐름을 **단일 LangGraph + LLM tool-calling agent**로 통합한다. LLM이 사용자 발화 + 대화 맥락 + 문서를 보고 적절한 도구를 자연 호출한다. 기존 sub-graph와 simple handler는 도구 안에서 호출 형태로 재활용해 작업량을 최소화한다.

---

## 2. 목표 / 비목표

### 목표

- **G1**: 자유 대화 흐름 안에서 LLM 이 도구(주제문 생성/부정문/요약/QA/적용 등)를 자연 호출.
- **G2**: 모든 응답이 동일한 `messages` 누적 흐름을 거치고 다음 턴이 자연스럽게 이어짐.
- **G3**: show-gy 도메인(문서 분석/요약/편집) 밖 요청은 명시적으로 거절. LLM 이 자유로워져도 "잡담 챗봇"이 되지 않음.
- **G4**: 기존 frontend/backend 응답 계약(`response_type`/`data`)을 0 변경으로 유지.
- **G5**: 기존 sub-graph(주제문/부정문/편집) 코드를 폐기하지 않고 도구 안에서 재사용.

### 비목표

- **NG1**: editor_delta(선택 영역 surgical 편집) 엔드포인트 변경. 별도 endpoint로 유지하되 같은 thread state 공유해 history 인지.
- **NG2**: 백엔드(7001) 변경. 채팅 로그 직렬화 호환만 깨지지 않게 응답 형태 유지.
- **NG3**: 새로운 사용자 입력 채널 추가 (예: 음성/파일 업로드 워크플로우).
- **NG4**: 응답 품질 평가 자동화 — 별도 작업.

---

## 3. 아키텍처

### 3.1 그래프 노드 구조

```
START
  ↓
filtering              # 욕설/금칙어 사전 차단 (정책 1)
  ↓
domain_guard           # 임베딩 유사도 + 키워드 — 도메인 밖이면 fast fail
  ↓
style_intent           # 팀장 스타일 의도 감지 + style_directive 생성
  ↓
dispatcher_agent  ⇌  tool_node        # ⭐ LLM tool-calling loop
  ↓
response_node          # 응답 정리 + response_type 결정 + title 생성
  ↓
ban_check              # 금칙어 마스킹 (정책 2)
  ↓
END
```

선형 + 단일 agent loop. 기존 5개 그래프가 1개로 합쳐진다.

### 3.2 dispatcher_agent 작동 원리

LangGraph 의 ToolNode + ChatModel.bind_tools 패턴.

```python
agent_llm = get_chat_model("dispatcher").bind_tools(TOOLS)

async def dispatcher_agent(state: LangGraphState):
    # 1) ToolMessage 노이즈 제거 (이전 턴 도구 결과는 다음 턴 prompt 에 안 들어감)
    history = filter_for_dispatcher(state.messages)
    # 2) 시스템 메시지 + 도메인 가드 룰 + 도구 사용 가이드
    system = build_dispatcher_system_prompt(state)
    # 3) LLM 호출 → AIMessage(tool_calls=[...])
    msg = await agent_llm.ainvoke([system, *history])
    return {"messages": [msg], "dispatcher_iterations": state.dispatcher_iterations + 1}


# tool_node 는 LangGraph prebuilt ToolNode 사용
tool_node = ToolNode(TOOLS)


# dispatcher → tool_node → dispatcher 루프 종료 조건
def should_continue(state) -> str:
    last = state.messages[-1]
    if state.dispatcher_iterations >= MAX_ITER:
        return "response_node"      # 안전장치
    if last.tool_calls:
        return "tool_node"
    return "response_node"
```

루프 한계:
- `MAX_ITER = 5` (안전장치)
- 일반적으로 1-2 iteration(분류 → 도구 호출 → 응답)이면 충분

### 3.3 도구 카탈로그

**즉시 응답형** (dispatcher_agent 가 결과 받아 자연 응답 작성):

| 도구 | 입력 | 출력 | 재사용 코드 | 비고 |
|---|---|---|---|---|
| `flex_document_tool` | query, document, history | str | `handle_flexible_document_task` | 자유 작업 |
| `apply_last_suggestion_tool` | query, document, history | `{revised_document, explain}` | `handle_apply_last_suggestion` | response_type=apply_document |
| `qa_tool` | question, document | str | `handle_qa` | 문서 기반 QA |
| `summary_tool` | document | str | `handle_summary` | 요약 |
| `apply_leader_style_tool` | query, document, style_profile | `{edited_sentences, format_hints, ...}` | `handle_apply_leader_style` | response_type=apply_leader_style |

**사용자 선택 필요형** (도구가 결과 + response_type 세팅 → 그래프가 END 로 빠짐, frontend UI 가 표시 후 다음 턴 진입):

| 도구 | 입력 | 출력 | 재사용 코드 | 비고 |
|---|---|---|---|---|
| `generate_topics_tool` | document | `[topics] + reference_sources` | `sub_selection_topic_graph.ainvoke` | 검색 API 포함, 느림 |
| `find_negatives_tool` | document, selected_topic_id | NegativeSentenceResponse | `sub_negative_selection_workflow.ainvoke` | |
| `edit_negatives_tool` | document, selected_negative_ids | edited_sentences | `sub_edit_workflow.ainvoke` | |

> sub-graph 호출 도구는 입력을 해당 sub-graph 의 State 스키마(`MainTopicState` / `NegativeState` / `EditState`)로 변환한 뒤 ainvoke 하고, 결과를 통합 `LangGraphState` 키로 다시 매핑한다. 기존 `state_exchange_node.py` 의 transform 함수들을 그대로 재사용한다.

**도메인 가드형**:

| 도구 | 동작 |
|---|---|
| `reject_out_of_scope_tool(reason)` | dispatcher 가 도메인 밖 요청이라 판단 시 호출. 거절 메시지 + response_type=exception |

### 3.4 도메인 가드 5층 (핵심 제약)

show-gy 는 문서 어시스턴트라는 정체성이 깨지지 않도록 5층 가드:

1. **filtering 노드** — 욕설/사전 정의 금칙어 즉시 차단.
2. **domain_guard 노드** — 임베딩 유사도(쿼리 vs 문서) + 키워드. 첫 턴에 score 가 임계값 미만이고 명백히 잡담/외부정보면 `domain_in_scope=False`. 후속 턴(같은 thread 안)은 자동 통과(기존 세션 우회 정책 유지).
3. **dispatcher_agent 시스템 프롬프트** — "show-gy 는 문서 어시스턴트. 잡담/외부 정보 검색/코딩 도움 등 도메인 밖 요청은 반드시 `reject_out_of_scope_tool` 호출. 일반 인사/도움말은 GENERAL_CHAT 의도로 짧게 응답하되, 그 외 잡담은 거절." + few-shot 예시.
4. **모든 도구의 문서 컨텍스트 의무** — 도구 함수 안에서 `document` 가 없거나 너무 짧으면 거절 응답 반환. LLM 이 문서 없이 도구를 부르면 자연스럽게 막힘.
5. **ban_check 노드** — 응답 직전 팀장 등록 금칙어/문맥 마스킹.

---

## 4. State 스키마

기존 `LangGraphState` (`states/state.py:14-68`) 모두 그대로 보존하고 2개 필드만 추가.

```python
@dataclass
class LangGraphState:
    # ... 기존 필드 모두 유지 (query, document, html_list, messages, ban_*, style_*, ...)

    # 🆕 추가
    domain_in_scope: bool = False        # domain_guard 판정 결과
    dispatcher_iterations: int = 0       # agent loop 안전 카운터 (max=5)
```

`messages` 는 LangGraph 의 `add_messages` reducer 가 Human/AI/Tool 메시지를 자동 누적한다. 별도 필드/수동 누적 불필요. 1단계의 `_append_simple_history` / `_get_prior_messages` 는 제거.

서브 State (`MainTopicState`, `NegativeState`, `EditState`, `ExceptionState`) 는 도구 안에서 sub-graph 를 호출할 때 그대로 사용. 변경 없음.

---

## 5. response_type 계약 (frontend 호환)

기존 응답 타입을 **변경 없이 유지**. 통합 그래프가 던지는 응답 형식은 0 변경.

| response_type | 어느 도구가 던지나 | data |
|---|---|---|
| `selection_main_topic` | generate_topics_tool | `final_response: [topics]` + reference_sources |
| `selection_negative_sentence` | find_negatives_tool | NegativeSentenceResponse 구조 |
| `final_edit` | edit_negatives_tool | edited_sentences, removed_sentences |
| `summary` | summary_tool | `final_response: str` |
| `qa` | qa_tool | `final_response: str` |
| `flex_document` | flex_document_tool | `final_response: str` |
| `apply_document` | apply_last_suggestion_tool | `final_response: explain (str)`, `revised_document: str` |
| `apply_leader_style` | apply_leader_style_tool | edited_sentences + format_hints + pdf_style_hint |
| `general_chat` | dispatcher_agent (도구 호출 없이 직접 응답) | `final_response: str` |
| `exception` | reject_out_of_scope_tool 또는 domain_guard fast fail | `final_response: error_msg` |

frontend / backend 0 변경. AI 내부 구조만 바뀐다.

---

## 6. messages 누적 정책

- LangGraph 가 자동 누적: HumanMessage(사용자 입력) → AIMessage(tool_calls) → ToolMessage(도구 결과) → AIMessage(최종 응답).
- **다음 턴 dispatcher_agent 에 주입 시 ToolMessage 필터링** — `filter_for_dispatcher` 헬퍼가 HumanMessage + 최종 AIMessage 만 슬라이딩 윈도우(6턴/3000자)로 전달. 이전 도구 결과 raw 텍스트가 prompt 에 다시 들어가지 않게.
- 기존 `slice_recent_messages` 헬퍼 재사용 후 ToolMessage 제거 한 줄 추가.
- 즉시 응답형 도구들도 LLM 호출 시 history 인자로 같은 슬라이스 받음 (기존 1단계 흐름 유지).

---

## 7. 마이그레이션 전략

### 7.1 파일 구조

```
chatbot/
  workflows/
    workflow.py                  # 기존 (보존, 롤백 카드)
    unified_workflow.py          # 🆕 통합 그래프
  agents/                        # 🆕
    dispatcher_agent.py          # LLM tool-calling 노드
    tools/                       # 🆕 도구 정의
      __init__.py                # TOOLS 리스트 export
      flex_document_tool.py
      apply_last_suggestion_tool.py
      qa_tool.py
      summary_tool.py
      apply_leader_style_tool.py
      generate_topics_tool.py
      find_negatives_tool.py
      edit_negatives_tool.py
      reject_out_of_scope_tool.py
  nodes/
    rule_node.py                 # filtering, ban_check 그대로
    domain_guard_node.py         # 🆕 (기존 first_query_direction_check_node 흡수)
    response_node.py             # 🆕 (기존 response_node 분리/이전)
  sevice.py                      # langgraph_app import 만 unified_workflow 로 교체
```

### 7.2 전환 단계

1. `unified_workflow.py` + `dispatcher_agent.py` + 도구 모듈 작성.
2. `domain_guard_node` 작성 (기존 `first_query_direction_check_node` 코드 + 키워드 보강).
3. `response_node` 신규 (도구 결과 → response_type / final_response 정리).
4. `sevice.py` 정리: `langgraph_app` import 를 `unified_workflow` 로 교체, `chatbot_request` 내부의 L0 키워드 매칭(`_is_main_workflow_query`/`_is_flexible_document_query`/`_APPLY_LAST_KEYWORDS` 분기) 제거, `_dispatch_simple`/`_append_simple_history`/`_get_prior_messages` 호출 제거.
5. 통합 그래프 작동 검증 (수동 시나리오 + 기존 회귀 시나리오).
6. 검증 후 dead code 파일 제거: `workflow.py`, `route.py`, sevice.py 의 `_append_simple_history`/`_get_prior_messages` 헬퍼, simple_handlers 의 `classify_intent` 및 L0 키워드 상수.

5번까지 같은 PR. 6번은 다음 PR (롤백 안전 카드).

### 7.3 회귀 위험 영역

- 사용자가 명시적으로 "주제문 추출" 같은 요청을 했을 때 `generate_topics_tool` 이 정상 호출되는지 (LLM 이 키워드 매칭 대신 의도 추론).
- selection_main_topic / selection_negative_sentence → 다음 턴 진입 시 dispatcher_agent 가 `selected_topic_id`/`selected_negative_id` 와 messages 를 보고 적절한 후속 도구(`find_negatives_tool`/`edit_negatives_tool`)를 부르는지.
- 도메인 밖 요청 ("날씨 알려줘") 거절이 frontend 에 동일한 exception 메시지로 표시되는지.
- editor_delta 엔드포인트가 같은 thread state.messages 를 정상 공유하는지.

---

## 8. 검증 / 테스트 계획

수동 시나리오 6개로 검증 (자동화는 후속):

1. **자유 작업** — "이 문서 보완할 부분 알려줘" → flex_document_tool → 텍스트 응답.
2. **자유 작업 후 적용** — 1번 결과 받은 후 "그대로 적용해줘" → apply_last_suggestion_tool → response_type=apply_document, Quill 에 본문 들어감.
3. **주제문 추출 (명시)** — "주제문 추출해줘" → generate_topics_tool → selection_main_topic. 검색 API 호출 확인.
4. **주제문 선택 후 부정문** — 3번에서 사용자가 1번 주제 선택 (action=selection_main_topic + selected_topic_id) → dispatcher_agent 가 find_negatives_tool 호출 → selection_negative_sentence.
5. **도메인 밖 거절** — "오늘 서울 날씨 알려줘" → reject_out_of_scope_tool → exception 메시지.
6. **다턴 맥락 유지** — 1번 → "방금 톤대로 다른 문단도 다듬어줘" → flex_document_tool 이 직전 응답 인지하고 자연 응답.

추가로 `_append_simple_history` 의 `Ambiguous update` 같은 명시 버그가 사라졌는지 로그 확인.

---

## 9. 한계 / 추후

- **LLM 호출 비용** — dispatcher_agent 가 매 요청 LLM 호출. 기존 키워드 매칭으로 빠르게 처리되던 케이스(인사 등)도 LLM 1회 더 든다. 데모 단계 비용은 무시 가능, 운영 시 LLM cascade(작은 모델 우선) 고려.
- **응답 시간** — dispatcher_agent + tool 호출(LLM N회) → 일반 자유 작업은 기존 대비 +1 LLM 호출 정도. 사용자 선택 도구(generate_topics)는 동일 (검색이 dominant).
- **사용자 선택 흐름의 명시성** — dispatcher_agent 가 messages 만 보고 "이전 주제문 5개 중 사용자가 1번을 골랐다 → 부정문 도구 부른다"를 정확히 추론해야 함. action 필드(`action="selection_main_topic"`)를 system prompt 에 명시적으로 노출해 보조.
- **검색 도구 오남용 방지** — `generate_topics_tool` description 에 "분 단위 소요, 사용자가 명시적으로 주제문 추출/주제 분석 요청한 경우에만" 강조. 그래도 LLM 이 잘못 부를 위험 → tool description 강화 + 향후 LLM-as-judge 검증 고려.
- **에디터 editor_delta 통합** — NG1 로 보류. 다음 PR 에서 통합 그래프 안의 도구로 흡수 검토.

---

## 10. 결정 기록

- **단일 dispatcher_agent vs ReAct prebuilt** — 정책 노드 유지 + 사용자 선택 multi-step UX 때문에 custom StateGraph 채택.
- **도구 호출 vs 평탄화** — sub-graph 코드 재사용 + 작업량 최소화 위해 도구 안 ainvoke 호출.
- **풀 통합 한 번에 vs 점진** — 사용자 결정: 한 번에 cutover. 기존 workflow.py 는 보존(롤백 카드).
- **frontend/backend 변경 여부** — 0 변경. 응답 계약 유지가 강한 제약.
