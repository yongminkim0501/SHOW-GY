# 통합 LangGraph (에이전틱 챗봇) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** show-gy AI 챗봇의 다층 라우팅(L0 키워드 + LLM 분류 + dispatcher_router) + 5개 그래프를 단일 LangGraph + LLM tool-calling agent로 통합한다.

**Architecture:** 정책 게이트(filtering → domain_guard → style_intent)가 LLM agent(`dispatcher_agent ⇌ ToolNode`)를 감싸는 hybrid 구조. 도구 9개는 기존 sub-graph / simple handler 를 thin wrapper 로 호출. 사용자 선택 필요 도구는 `Command(goto="response_node")` 로 dispatcher loop 를 건너뛰고 즉시 응답. frontend / backend 응답 계약은 0 변경.

**Tech Stack:** LangGraph 0.4+ (StateGraph, ToolNode, InjectedState, Command), langchain-core (@tool, ChatPromptTemplate, MessagesPlaceholder), 기존 ChatModel router (`chatbot.config.model_router.get_chat_model`).

**Spec:** `docs/superpowers/specs/2026-05-30-unified-langgraph-design.md` (commit `05bdee2`)

**Branch:** `temp/530`

---

## File Structure

**Create:**
- `chatbot/agents/__init__.py`
- `chatbot/agents/dispatcher_agent.py` — LLM tool-calling 노드
- `chatbot/agents/tools/__init__.py` — TOOLS 리스트 export
- `chatbot/agents/tools/flex_document_tool.py`
- `chatbot/agents/tools/apply_last_suggestion_tool.py`
- `chatbot/agents/tools/qa_tool.py`
- `chatbot/agents/tools/summary_tool.py`
- `chatbot/agents/tools/apply_leader_style_tool.py`
- `chatbot/agents/tools/generate_topics_tool.py`
- `chatbot/agents/tools/find_negatives_tool.py`
- `chatbot/agents/tools/edit_negatives_tool.py`
- `chatbot/agents/tools/reject_out_of_scope_tool.py`
- `chatbot/nodes/domain_guard_node.py`
- `chatbot/nodes/unified_response_node.py`
- `chatbot/workflows/unified_workflow.py`
- `test/test_unified_workflow.py`

**Modify:**
- `chatbot/states/state.py:14-68` — `domain_in_scope`, `dispatcher_iterations` 필드 추가
- `chatbot/sevice.py` — `langgraph_app` import 교체, `chatbot_request` 내부 L0 라우팅 코드 제거

**Preserve (untouched, rollback safety):**
- `chatbot/workflows/workflow.py` (기존 메인 그래프)
- `chatbot/nodes/route.py` (기존 dispatcher_router)
- 기존 `sub_*_workflow.py` 4개 (도구 안에서 호출)
- 기존 `chatbot/handlers/simple_handlers.py` 의 handler 함수들 (도구 안에서 호출)
- frontend / backend / response 계약

---

## Task 1: State 스키마 확장

**Files:**
- Modify: `chatbot/states/state.py:14-68`
- Test: `test/test_state_unified.py`

- [ ] **Step 1: 테스트 파일 작성**

```python
# test/test_state_unified.py
from chatbot.states.state import LangGraphState


def test_state_has_domain_in_scope_default_false():
    s = LangGraphState()
    assert hasattr(s, "domain_in_scope")
    assert s.domain_in_scope is False


def test_state_has_dispatcher_iterations_default_zero():
    s = LangGraphState()
    assert hasattr(s, "dispatcher_iterations")
    assert s.dispatcher_iterations == 0
```

- [ ] **Step 2: 테스트 실행해서 실패 확인**

Run: `cd /Users/yongmin/Desktop/캡스톤_개발/show-gy-AI && source venv/bin/activate && pytest test/test_state_unified.py -v`
Expected: `AttributeError: 'LangGraphState' object has no attribute 'domain_in_scope'`

- [ ] **Step 3: state.py 에 필드 2개 추가**

`chatbot/states/state.py` 의 `LangGraphState` 클래스 마지막 필드 다음에 다음을 추가 (기존 필드 모두 보존):

```python
    # 🆕 통합 LangGraph 추가 필드
    domain_in_scope: bool = False        # domain_guard 판정 결과
    dispatcher_iterations: int = 0       # agent loop 안전 카운터 (max=5)
```

- [ ] **Step 4: 테스트 실행해서 통과 확인**

Run: `pytest test/test_state_unified.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add chatbot/states/state.py test/test_state_unified.py
git commit -m "feat(state): 통합 LangGraph용 domain_in_scope/dispatcher_iterations 필드 추가"
```

---

## Task 2: domain_guard 노드

**Files:**
- Create: `chatbot/nodes/domain_guard_node.py`
- Test: `test/test_domain_guard_node.py`

기존 `rule_node.py:27-44` 의 `first_query_direction_check_node` 코드를 베이스로 + 후속 턴 자동 통과 + 명시적 도메인 키워드 보강.

- [ ] **Step 1: 테스트 작성**

```python
# test/test_domain_guard_node.py
import pytest
from chatbot.nodes.domain_guard_node import domain_guard_node
from chatbot.states.state import LangGraphState
from langchain_core.messages import HumanMessage


@pytest.mark.asyncio
async def test_subsequent_turn_in_thread_always_in_scope():
    # 같은 thread 안 (messages 가 비어 있지 않음) 은 자동 통과
    s = LangGraphState(query="아무거나", messages=[HumanMessage(content="prev")])
    result = await domain_guard_node(s)
    assert result["domain_in_scope"] is True


@pytest.mark.asyncio
async def test_f_word_check_forces_out_of_scope():
    # filtering 에서 욕설 적중되면 domain_in_scope=False
    s = LangGraphState(
        query="아무거나",
        f_word_check=True,
        messages=[HumanMessage(content="prev")],
    )
    result = await domain_guard_node(s)
    assert result["domain_in_scope"] is False


@pytest.mark.asyncio
async def test_first_turn_explicit_document_keyword_in_scope():
    # 첫 턴이지만 명시적 문서 키워드 → 통과
    s = LangGraphState(
        query="이 문서 보완할 부분 알려줘",
        document="아주 긴 문서 본문 ..." * 50,
        messages=[],
    )
    result = await domain_guard_node(s)
    assert result["domain_in_scope"] is True


@pytest.mark.asyncio
async def test_first_turn_no_document_out_of_scope():
    # 첫 턴 + 문서 없음 + 잡담성 쿼리 → 차단
    s = LangGraphState(query="오늘 날씨 어때", document="", messages=[])
    result = await domain_guard_node(s)
    assert result["domain_in_scope"] is False
```

- [ ] **Step 2: 테스트 실행해서 실패 확인**

Run: `pytest test/test_domain_guard_node.py -v`
Expected: ModuleNotFoundError (파일 아직 없음)

- [ ] **Step 3: domain_guard_node 구현**

```python
# chatbot/nodes/domain_guard_node.py
"""
도메인 가드 노드 — show-gy 는 문서 어시스턴트라는 정체성을 그래프 레벨에서 강제.

판정 로직 (우선순위):
1. messages 가 비어 있지 않음 (후속 턴) → 자동 통과 (기존 세션 우회 정책 유지)
2. 명시적 문서/작업 키워드 매칭 → 통과
3. document 가 있고 쿼리가 너무 짧지 않음 → 임베딩 유사도 검증
4. 그 외 → 차단

기존 `chatbot/nodes/rule_node.py:27-44` 의 first_query_direction_check_node 를 흡수.
"""
from chatbot.states.state import LangGraphState


# 명시적으로 문서 작업/도메인 안임을 가리키는 키워드 (확장 가능)
_DOMAIN_KEYWORDS = (
    "문서", "보고서", "초안", "주제", "주제문", "부정문",
    "요약", "정리", "분석", "평가", "약점", "강점", "장점",
    "단점", "장단점", "보완", "개선", "한계", "리뷰",
    "수정", "고쳐", "다듬", "다시 써", "재작성", "추가",
    "삽입", "삭제", "지워", "톤", "어조", "스타일",
    "팀장", "팀 규칙", "적용", "반영", "너가 해",
    "doc", "document",
)


def _has_domain_keyword(q: str) -> bool:
    if not q:
        return False
    lower = q.lower()
    return any(k.lower() in lower for k in _DOMAIN_KEYWORDS)


async def domain_guard_node(state: LangGraphState) -> dict:
    """state.domain_in_scope 를 결정해서 반환."""
    # 0) filtering 노드에서 욕설/금칙어 차단 적중되면 도메인 밖으로 강제
    if state.f_word_check:
        return {"domain_in_scope": False}

    # 1) 같은 thread 후속 턴은 이미 문서 맥락 안에 있음
    if state.messages and len(state.messages) > 0:
        return {"domain_in_scope": True}

    query = (state.query or "").strip()
    document = (state.document or "").strip()

    # 2) 명시적 도메인 키워드 매칭
    if _has_domain_keyword(query):
        return {"domain_in_scope": True}

    # 3) 문서가 충분히 있고 쿼리가 너무 짧지 않으면 통과 (관대 정책)
    if document and len(document) >= 100 and len(query) >= 2:
        return {"domain_in_scope": True}

    # 4) 그 외 차단
    return {"domain_in_scope": False}
```

- [ ] **Step 4: 테스트 실행해서 통과 확인**

Run: `pytest test/test_domain_guard_node.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add chatbot/nodes/domain_guard_node.py test/test_domain_guard_node.py
git commit -m "feat(nodes): domain_guard_node 신설 (도메인 가드 5층 중 2층)"
```

---

## Task 3: tools 디렉토리 + reject_out_of_scope_tool

**Files:**
- Create: `chatbot/agents/__init__.py` (빈 파일)
- Create: `chatbot/agents/tools/__init__.py`
- Create: `chatbot/agents/tools/reject_out_of_scope_tool.py`
- Test: `test/test_reject_tool.py`

- [ ] **Step 1: 테스트 작성**

```python
# test/test_reject_tool.py
import pytest
from langgraph.types import Command
from chatbot.agents.tools.reject_out_of_scope_tool import reject_out_of_scope_tool


@pytest.mark.asyncio
async def test_reject_returns_command_with_exception_response_type():
    # @tool 로 감싸진 함수는 .ainvoke 로 호출
    result = await reject_out_of_scope_tool.ainvoke(
        {"reason": "사용자가 날씨를 물었음"}
    )
    assert isinstance(result, Command)
    update = result.update
    assert update["response_type"] == "exception"
    assert "SHOW-GY" in update["final_response"]
```

- [ ] **Step 2: 빈 패키지 파일 만들기**

```bash
mkdir -p chatbot/agents/tools
touch chatbot/agents/__init__.py chatbot/agents/tools/__init__.py
```

- [ ] **Step 3: 테스트 실행해서 실패 확인**

Run: `pytest test/test_reject_tool.py -v`
Expected: ModuleNotFoundError (reject_out_of_scope_tool 없음)

- [ ] **Step 4: reject_out_of_scope_tool 구현**

```python
# chatbot/agents/tools/reject_out_of_scope_tool.py
"""
도메인 밖 요청 거절 도구.

dispatcher_agent 가 사용자 발화가 문서 작업과 무관하다고 판단했을 때 호출.
Command(update=...) 로 state.response_type=exception 세팅 + 즉시 response_node 로 점프.
"""
from langchain_core.tools import tool
from langgraph.types import Command


SERVICE_REFUSAL_MESSAGE = (
    "죄송합니다. SHOW-GY는 문서 분석/요약/편집 전용 어시스턴트입니다. "
    "해당 요청은 지원하지 않습니다. "
    "다음 기능을 이용해 보세요: 문서 분석, 요약, 부정문 찾기, 문서 편집, 문서 내용 질의응답."
)


@tool
async def reject_out_of_scope_tool(reason: str) -> Command:
    """문서 작업 도메인 밖 요청(잡담/외부 정보 검색/코딩 도움 등)을 정중히 거절한다.

    Args:
        reason: 왜 도메인 밖이라고 판단했는지의 짧은 사유 (로그/디버그용).
    """
    return Command(
        update={
            "response_type": "exception",
            "final_response": SERVICE_REFUSAL_MESSAGE,
        },
        goto="unified_response_node",
    )
```

- [ ] **Step 5: 테스트 실행해서 통과 확인**

Run: `pytest test/test_reject_tool.py -v`
Expected: 1 passed

- [ ] **Step 6: Commit**

```bash
git add chatbot/agents/ test/test_reject_tool.py
git commit -m "feat(agents): tools 디렉토리 신설 + reject_out_of_scope_tool"
```

---

## Task 4: 즉시 응답형 도구 5개

각 도구는 기존 `chatbot/handlers/simple_handlers.py` 의 핸들러를 그대로 호출하는 thin wrapper. `InjectedState` 로 state 에서 document/history/style_profile 가져옴.

**Files:**
- Create: `chatbot/agents/tools/flex_document_tool.py`
- Create: `chatbot/agents/tools/apply_last_suggestion_tool.py`
- Create: `chatbot/agents/tools/qa_tool.py`
- Create: `chatbot/agents/tools/summary_tool.py`
- Create: `chatbot/agents/tools/apply_leader_style_tool.py`
- Test: `test/test_immediate_response_tools.py`

- [ ] **Step 1: 통합 테스트 작성 (도구별 shape 검증)**

```python
# test/test_immediate_response_tools.py
import pytest
from unittest.mock import patch, AsyncMock
from langchain_core.messages import HumanMessage
from chatbot.states.state import LangGraphState
from chatbot.agents.tools.flex_document_tool import flex_document_tool
from chatbot.agents.tools.apply_last_suggestion_tool import apply_last_suggestion_tool
from chatbot.agents.tools.qa_tool import qa_tool
from chatbot.agents.tools.summary_tool import summary_tool


def _make_state(query="테스트", document="문서" * 100, messages=None):
    return LangGraphState(
        query=query,
        document=document,
        messages=messages or [HumanMessage(content=query)],
    )


@pytest.mark.asyncio
async def test_flex_document_tool_calls_handler():
    state = _make_state()
    fake_response = {"data": {"final_response": "보완 제안 텍스트"}}
    with patch(
        "chatbot.agents.tools.flex_document_tool.handle_flexible_document_task",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await flex_document_tool.ainvoke({
            "query": "보완할 부분 알려줘",
            "state": state,
        })
    assert "보완 제안 텍스트" in result


@pytest.mark.asyncio
async def test_apply_last_suggestion_tool_returns_command():
    from langgraph.types import Command
    state = _make_state()
    fake_response = {
        "data": {
            "final_response": "단점 섹션 추가했어요",
            "revised_document": "보완된 본문...",
        }
    }
    with patch(
        "chatbot.agents.tools.apply_last_suggestion_tool.handle_apply_last_suggestion",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await apply_last_suggestion_tool.ainvoke({
            "query": "그대로 적용해줘",
            "state": state,
        })
    assert isinstance(result, Command)
    assert result.update["response_type"] == "apply_document"
    assert result.update["final_response"] == "단점 섹션 추가했어요"
    assert result.update["revised_document"] == "보완된 본문..."


@pytest.mark.asyncio
async def test_qa_tool_returns_text():
    state = _make_state()
    fake_response = {"data": {"final_response": "답변 텍스트"}}
    with patch(
        "chatbot.agents.tools.qa_tool.handle_qa",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await qa_tool.ainvoke({
            "question": "이 문서의 정확도는?",
            "state": state,
        })
    assert "답변 텍스트" in result


@pytest.mark.asyncio
async def test_summary_tool_returns_text():
    state = _make_state()
    fake_response = {"data": {"final_response": "요약본"}}
    with patch(
        "chatbot.agents.tools.summary_tool.handle_summary",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await summary_tool.ainvoke({"state": state})
    assert "요약본" in result
```

- [ ] **Step 2: 테스트 실행해서 실패 확인**

Run: `pytest test/test_immediate_response_tools.py -v`
Expected: ModuleNotFoundError (도구 파일들 없음)

- [ ] **Step 3: flex_document_tool 구현**

```python
# chatbot/agents/tools/flex_document_tool.py
"""
자유 문서 작업 도구.

요약/재구성/검색/수정/추가/평가/약점/한계/보완 등 정형 워크플로우가 아닌
모든 자유 발화를 처리한다. 기존 handle_flexible_document_task 를 호출하는 thin wrapper.
"""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_flexible_document_task


@tool
async def flex_document_tool(
    query: str,
    state: Annotated[LangGraphState, InjectedState],
) -> str:
    """문서에 대한 자유 작업: 요약/재구성/평가/약점/강점/장단점/보완점/개선점/한계 분석,
    문서 내부 검색/설명, 문장·문단 수정/보완/추가 초안 작성.

    정형 흐름(주제문 5개 추출, 부정문 선정, 편집)이 아닌 모든 자유 발화에 사용한다.

    Args:
        query: 사용자 요청 (그대로 또는 LLM 이 압축해서 전달).
    """
    document = state.document or ""
    history = state.messages or []
    result = await handle_flexible_document_task(query, document, history=history)
    data = (result or {}).get("data") or {}
    return data.get("final_response") or "요청을 처리할 수 없습니다."
```

- [ ] **Step 4: apply_last_suggestion_tool 구현**

```python
# chatbot/agents/tools/apply_last_suggestion_tool.py
"""
직전 AI 제안을 현재 문서에 직접 반영하는 도구.

response_type=apply_document 를 신호로 던지고 unified_response_node 로 점프.
"""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_apply_last_suggestion


@tool
async def apply_last_suggestion_tool(
    query: str,
    state: Annotated[LangGraphState, InjectedState],
) -> Command:
    """직전 대화에서 AI 가 제안한 보완/수정/추가 내용을 현재 문서에 직접 반영한다.

    사용자가 '그대로 적용해줘', '너가 해줘', '반영해줘' 같은 후속 명령을 했을 때 호출.

    Args:
        query: 사용자 후속 요청.
    """
    document = state.document or ""
    history = state.messages or []
    result = await handle_apply_last_suggestion(query, document, history=history)
    data = (result or {}).get("data") or {}
    return Command(
        update={
            "response_type": "apply_document",
            "final_response": data.get("final_response") or "직전 제안을 반영했습니다.",
            "revised_document": data.get("revised_document") or "",
        },
        goto="unified_response_node",
    )
```

- [ ] **Step 5: qa_tool 구현**

```python
# chatbot/agents/tools/qa_tool.py
"""문서 기반 질의응답 도구. 기존 handle_qa 를 호출하는 thin wrapper."""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_qa


@tool
async def qa_tool(
    question: str,
    state: Annotated[LangGraphState, InjectedState],
) -> str:
    """사용자가 '이 문서에서 ~~ 가 뭐야?' 처럼 문서 내용에 대해 묻는 경우 호출.

    Args:
        question: 사용자 질문.
    """
    document = state.document or ""
    result = await handle_qa(question, document)
    data = (result or {}).get("data") or {}
    return data.get("final_response") or "답변을 생성할 수 없습니다."
```

- [ ] **Step 6: summary_tool 구현**

```python
# chatbot/agents/tools/summary_tool.py
"""문서 요약 도구. 기존 handle_summary 를 호출하는 thin wrapper."""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_summary


@tool
async def summary_tool(
    state: Annotated[LangGraphState, InjectedState],
) -> str:
    """사용자가 '이 문서 요약해줘' 처럼 명시적으로 요약을 요청했을 때만 호출.

    자유 평가/분석은 flex_document_tool 을 사용한다.
    """
    document = state.document or ""
    query = state.query or "요약해줘"
    result = await handle_summary(query, document)
    data = (result or {}).get("data") or {}
    return data.get("final_response") or "요약을 생성할 수 없습니다."
```

- [ ] **Step 7: apply_leader_style_tool 구현**

```python
# chatbot/agents/tools/apply_leader_style_tool.py
"""팀장 스타일 적용 도구. 기존 handle_apply_leader_style 호출."""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_apply_leader_style


@tool
async def apply_leader_style_tool(
    state: Annotated[LangGraphState, InjectedState],
) -> Command:
    """사용자가 '팀장 스타일로 다듬어줘', '팀장님 톤으로' 같이 팀장 스타일 적용을
    명시적으로 요청한 경우 호출.
    """
    query = state.query or ""
    document = state.document or ""
    style_profile = state.style_profile or ""
    result = await handle_apply_leader_style(
        query=query,
        document_text=document,
        style_profile=style_profile,
    )
    data = (result or {}).get("data") or {}
    return Command(
        update={
            "response_type": "apply_leader_style",
            "final_response": data.get("final_response") or {},
        },
        goto="unified_response_node",
    )
```

- [ ] **Step 8: 테스트 실행해서 통과 확인**

Run: `pytest test/test_immediate_response_tools.py -v`
Expected: 4 passed

- [ ] **Step 9: Commit**

```bash
git add chatbot/agents/tools/ test/test_immediate_response_tools.py
git commit -m "feat(tools): 즉시 응답형 도구 5개 (flex/apply_last/qa/summary/apply_leader_style)"
```

---

## Task 5: 사용자 선택형 도구 3개

기존 sub-graph (selection_main_topic / negative_selection / edit) 를 도구 안에서 ainvoke. State 변환은 기존 `state_exchange_node.py` 의 transform 함수 재사용 또는 동등 로직.

**Files:**
- Create: `chatbot/agents/tools/generate_topics_tool.py`
- Create: `chatbot/agents/tools/find_negatives_tool.py`
- Create: `chatbot/agents/tools/edit_negatives_tool.py`
- Test: `test/test_selection_tools.py`

- [ ] **Step 1: 테스트 작성 (mock sub-graph)**

```python
# test/test_selection_tools.py
import pytest
from unittest.mock import patch, AsyncMock
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from chatbot.states.state import LangGraphState
from chatbot.agents.tools.generate_topics_tool import generate_topics_tool
from chatbot.agents.tools.find_negatives_tool import find_negatives_tool
from chatbot.agents.tools.edit_negatives_tool import edit_negatives_tool


def _state(**kwargs):
    base = dict(
        query="테스트",
        document="문서 본문..." * 50,
        messages=[HumanMessage(content="test")],
    )
    base.update(kwargs)
    return LangGraphState(**base)


@pytest.mark.asyncio
async def test_generate_topics_tool_returns_command_with_topics():
    fake_sub_result = {
        "final_response": [{"key_id": "1", "main_topic_sentence": "주제1"}],
        "reference_sources": [{"provider": "google", "url": "https://x"}],
    }
    state = _state()
    with patch(
        "chatbot.agents.tools.generate_topics_tool.sub_selection_topic_graph.ainvoke",
        new=AsyncMock(return_value=fake_sub_result),
    ):
        result = await generate_topics_tool.ainvoke({"state": state})
    assert isinstance(result, Command)
    assert result.update["response_type"] == "selection_main_topic"
    assert result.update["final_response"][0]["key_id"] == "1"


@pytest.mark.asyncio
async def test_find_negatives_tool_requires_selected_topic_id():
    state = _state(selected_topic_id="")
    result = await find_negatives_tool.ainvoke({"state": state})
    assert isinstance(result, Command)
    assert result.update["response_type"] == "exception"


@pytest.mark.asyncio
async def test_edit_negatives_tool_requires_selected_negative_id():
    state = _state(selected_negative_id="")
    result = await edit_negatives_tool.ainvoke({"state": state})
    assert isinstance(result, Command)
    assert result.update["response_type"] == "exception"
```

- [ ] **Step 2: 테스트 실행해서 실패 확인**

Run: `pytest test/test_selection_tools.py -v`
Expected: ModuleNotFoundError

- [ ] **Step 3: generate_topics_tool 구현**

```python
# chatbot/agents/tools/generate_topics_tool.py
"""
주제문 5개 생성 도구.

검색 API(Google CSE / Naver / Jina Reader / Jina Reranker)를 호출하므로 느림(수십 초~분).
사용자가 명시적으로 '주제문 추출', '주제 분석', '주제문 5개 만들어줘' 같이 요청한 경우에만 호출.
"""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_main_topic_selection_workflow import sub_selection_topic_graph


@tool
async def generate_topics_tool(
    state: Annotated[LangGraphState, InjectedState],
) -> Command:
    """사용자가 '주제문 추출/생성', '주제 분석', '주제문 5개 만들어' 같이 *명시적으로*
    주제문 추출을 요청한 경우에만 호출한다.

    경고: 외부 검색 API 를 다 도는 비싼 도구. 자유 평가/분석은 flex_document_tool 사용.
    """
    sub_input = {
        "main_topic": [],
        "query": state.query or "",
        "input_docs_check": bool(state.input_docs_check),
        "input_docs": [],
        "has_input_docs": bool(state.input_docs_check),
        "search_query": "",
        "redis_original_id": state.redis_original_key or "",
        "final_response": [],
        "reference_sources": [],
        "style_directive": state.style_directive or "",
    }
    sub_result = await sub_selection_topic_graph.ainvoke(sub_input)

    topics = sub_result.get("final_response") or sub_result.get("main_topic") or []
    references = sub_result.get("reference_sources") or []

    return Command(
        update={
            "response_type": "selection_main_topic",
            "final_response": topics,
            "reference_sources": references,
        },
        goto="unified_response_node",
    )
```

- [ ] **Step 4: find_negatives_tool 구현**

```python
# chatbot/agents/tools/find_negatives_tool.py
"""
부정문 선정 도구.

선행 조건: state.selected_topic_id 가 있어야 함 (사용자가 주제문 5개 중 하나를 선택한 후 진입).
"""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_negative_selection_workflow import negative_sub_graph


@tool
async def find_negatives_tool(
    state: Annotated[LangGraphState, InjectedState],
) -> Command:
    """사용자가 주제문을 선택한 직후(state.selected_topic_id 가 채워진 상태)
    부정문(주제와 안 맞는 문장)을 찾아달라고 요청했을 때 호출한다.

    selected_topic_id 가 없으면 거절 응답을 반환한다.
    """
    if not state.selected_topic_id:
        return Command(
            update={
                "response_type": "exception",
                "final_response": "먼저 주제문을 선택해 주세요.",
            },
            goto="unified_response_node",
        )

    sub_input = {
        "redis_original_id": state.redis_original_key or "",
        "main_topic": state.main_topic or "",
        "negative_sentence_list": [],
        "final_response": None,
    }
    sub_result = await negative_sub_graph.ainvoke(sub_input)

    final = sub_result.get("final_response") or {}
    return Command(
        update={
            "response_type": "selection_negative_sentence",
            "final_response": final,
        },
        goto="unified_response_node",
    )
```

- [ ] **Step 5: edit_negatives_tool 구현**

```python
# chatbot/agents/tools/edit_negatives_tool.py
"""
부정문 편집 도구.

선행 조건: state.selected_negative_id 가 있어야 함 (사용자가 부정문 중 선택한 후 진입).
"""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_edit_workflow import edit_sub_graph


@tool
async def edit_negatives_tool(
    state: Annotated[LangGraphState, InjectedState],
) -> Command:
    """사용자가 부정문을 선택한 직후(state.selected_negative_id 가 채워진 상태)
    선택된 부정문들을 편집/수정해달라고 요청했을 때 호출한다.

    selected_negative_id 가 없으면 거절 응답을 반환한다.
    """
    if not state.selected_negative_id:
        return Command(
            update={
                "response_type": "exception",
                "final_response": "먼저 수정할 부정문을 선택해 주세요.",
            },
            goto="unified_response_node",
        )

    sub_input = {
        "redis_original_key": state.redis_original_key or "",
        "negative_sentence_list": [],   # sub_graph 가 redis 에서 직접 조회
        "final_edit_response": [],
        "removed_sentences": [],
        "style_profile": state.style_profile or "",
        "style_directive": state.style_directive or "",
        "use_internal_llm": False,
        "fallback_reason": "",
    }
    sub_result = await edit_sub_graph.ainvoke(sub_input)

    return Command(
        update={
            "response_type": "final_edit",
            "final_edit_response": sub_result.get("final_edit_response") or [],
            "removed_sentences": sub_result.get("removed_sentences") or [],
        },
        goto="unified_response_node",
    )
```

- [ ] **Step 6: 테스트 실행해서 통과 확인**

Run: `pytest test/test_selection_tools.py -v`
Expected: 3 passed

- [ ] **Step 7: tools/__init__.py 에 TOOLS 리스트 export**

```python
# chatbot/agents/tools/__init__.py
"""dispatcher_agent 의 bind_tools 에 넘길 도구 카탈로그."""
from chatbot.agents.tools.reject_out_of_scope_tool import reject_out_of_scope_tool
from chatbot.agents.tools.flex_document_tool import flex_document_tool
from chatbot.agents.tools.apply_last_suggestion_tool import apply_last_suggestion_tool
from chatbot.agents.tools.qa_tool import qa_tool
from chatbot.agents.tools.summary_tool import summary_tool
from chatbot.agents.tools.apply_leader_style_tool import apply_leader_style_tool
from chatbot.agents.tools.generate_topics_tool import generate_topics_tool
from chatbot.agents.tools.find_negatives_tool import find_negatives_tool
from chatbot.agents.tools.edit_negatives_tool import edit_negatives_tool


TOOLS = [
    flex_document_tool,
    apply_last_suggestion_tool,
    qa_tool,
    summary_tool,
    apply_leader_style_tool,
    generate_topics_tool,
    find_negatives_tool,
    edit_negatives_tool,
    reject_out_of_scope_tool,
]
```

- [ ] **Step 8: Commit**

```bash
git add chatbot/agents/tools/ test/test_selection_tools.py
git commit -m "feat(tools): 사용자 선택형 도구 3개 + TOOLS 카탈로그"
```

---

## Task 6: dispatcher_agent 노드

**Files:**
- Create: `chatbot/agents/dispatcher_agent.py`
- Test: `test/test_dispatcher_agent.py`

- [ ] **Step 1: 테스트 작성**

```python
# test/test_dispatcher_agent.py
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from langchain_core.messages import HumanMessage, AIMessage
from chatbot.states.state import LangGraphState


@pytest.mark.asyncio
async def test_dispatcher_agent_returns_messages_and_increments_iter():
    from chatbot.agents.dispatcher_agent import dispatcher_agent
    state = LangGraphState(
        query="이 문서 보완할 부분 알려줘",
        document="문서..." * 100,
        messages=[HumanMessage(content="이 문서 보완할 부분 알려줘")],
        dispatcher_iterations=0,
    )
    fake_ai_msg = AIMessage(content="응답", tool_calls=[])
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=fake_ai_msg)
    mock_llm.bind_tools = MagicMock(return_value=mock_llm)
    with patch(
        "chatbot.agents.dispatcher_agent.get_chat_model",
        return_value=mock_llm,
    ):
        result = await dispatcher_agent(state)
    assert "messages" in result
    assert result["messages"][0] is fake_ai_msg
    assert result["dispatcher_iterations"] == 1
```

- [ ] **Step 2: 테스트 실행해서 실패 확인**

Run: `pytest test/test_dispatcher_agent.py -v`
Expected: ModuleNotFoundError

- [ ] **Step 3: dispatcher_agent 구현**

```python
# chatbot/agents/dispatcher_agent.py
"""
LLM tool-calling agent — show-gy 통합 챗봇의 라우팅 뇌.

system prompt:
- show-gy 는 문서 어시스턴트 (도메인 가드 명시)
- 사용자 발화 + messages + 현재 문서 컨텍스트를 보고 적절한 도구를 부른다
- 도메인 밖이면 reject_out_of_scope_tool
- 정형 워크플로우(주제문 추출)는 *명시적 요청* 일 때만
- 그 외 자유 작업은 flex_document_tool
"""
from langchain_core.messages import SystemMessage, BaseMessage, ToolMessage
from langchain_core.prompts import ChatPromptTemplate

from chatbot.states.state import LangGraphState
from chatbot.config.model_router import get_chat_model
from chatbot.agents.tools import TOOLS


MAX_DISPATCHER_ITER = 5

_DISPATCHER_SYSTEM = """너는 SHOW-GY 통합 챗봇의 라우터다. show-gy 는 문서 분석/요약/편집 전용 어시스턴트.

[엄격한 도메인 가드 — 매우 중요]
- show-gy 와 무관한 잡담, 외부 정보 검색(날씨/뉴스/주가), 코딩 도움, 농담, 일반 상식 질문은
  반드시 reject_out_of_scope_tool 을 호출해 거절해라.
- 인사/감사/도움말 같은 짧은 일반 대화는 도구 없이 한 줄로 짧게 응답.
- 단, "분석/평가/약점/강점/장단점/보완점/한계" 같은 메타 발화는 *문서에 대한* 자유 작업이므로 flex_document_tool 을 호출해라.

[도구 선택 가이드]
- 자유 작업(요약/평가/약점/강점/보완점/한계/리뷰/재구성/수정 제안/추가 초안) → flex_document_tool
- 직전 AI 제안을 문서에 직접 반영 ("그대로 적용해줘", "너가 해줘", "반영해줘") → apply_last_suggestion_tool
- 문서에 대한 사실 질문 ("정확도가 몇이야?", "어떤 기술 쓰지?") → qa_tool
- 명시적 요약 요청 ("3문장으로 요약", "줄여줘") → summary_tool
- "팀장 스타일/톤/어조로" 명시 → apply_leader_style_tool
- *명시적* 주제문 추출/생성 ("주제문 5개 만들어줘", "주제 분석해줘", "주제문 추출") → generate_topics_tool
  ⚠ 비싼 검색 도구. 사용자가 주제문이라는 단어를 명시했을 때만.
- state.selected_topic_id 가 있고 사용자가 부정문/안 맞는 문장 찾기 요청 → find_negatives_tool
- state.selected_negative_id 가 있고 사용자가 편집/수정 요청 → edit_negatives_tool

[작동 규칙]
- 한 번에 한 도구만 호출.
- 도구 결과를 받아 사용자에게 자연어로 응답하거나, 도구가 Command 로 응답을 이미 세팅했으면 그대로 종료.
- 모호하면 flex_document_tool 을 기본으로 선택해라. 사용자 의도가 불분명하다고 추가 질문하지 마라."""


def _filter_for_dispatcher(messages: list[BaseMessage]) -> list[BaseMessage]:
    """이전 턴의 ToolMessage 는 dispatcher prompt 에 넣지 않는다.

    같은 턴 안 ToolMessage 는 LangGraph 가 자동으로 직전 AIMessage 와 짝지어
    같이 보내주므로, 여기서는 historical ToolMessage 만 잘라낸다.

    단순 휴리스틱: 가장 최근 HumanMessage 이후의 메시지만 보존,
    그 이전의 ToolMessage 는 모두 제거.
    """
    if not messages:
        return []
    last_human_idx = -1
    for i, m in enumerate(messages):
        if m.__class__.__name__ == "HumanMessage":
            last_human_idx = i
    if last_human_idx == -1:
        return [m for m in messages if not isinstance(m, ToolMessage)]
    head = [m for m in messages[:last_human_idx] if not isinstance(m, ToolMessage)]
    tail = messages[last_human_idx:]
    # head 는 최근 6턴 정도로 자른다
    if len(head) > 12:
        head = head[-12:]
    return head + tail


async def dispatcher_agent(state: LangGraphState) -> dict:
    """LLM 에 messages + 도구 카탈로그를 주고 다음 행동을 결정시킨다."""
    history = _filter_for_dispatcher(state.messages or [])
    system = SystemMessage(content=_DISPATCHER_SYSTEM)

    llm = get_chat_model("decision", temperature=0.0).bind_tools(TOOLS)
    ai_msg = await llm.ainvoke([system, *history])

    return {
        "messages": [ai_msg],
        "dispatcher_iterations": (state.dispatcher_iterations or 0) + 1,
    }
```

- [ ] **Step 4: 테스트 실행해서 통과 확인**

Run: `pytest test/test_dispatcher_agent.py -v`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add chatbot/agents/dispatcher_agent.py test/test_dispatcher_agent.py
git commit -m "feat(agents): dispatcher_agent (LLM tool-calling) 노드 신설"
```

---

## Task 7: unified_response_node 노드

도구가 Command 로 state 에 final_response/response_type 세팅한 결과 + dispatcher_agent 의 최종 AIMessage 텍스트를 정리해서 최종 응답으로.

**Files:**
- Create: `chatbot/nodes/unified_response_node.py`
- Test: `test/test_unified_response_node.py`

- [ ] **Step 1: 테스트 작성**

```python
# test/test_unified_response_node.py
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from chatbot.nodes.unified_response_node import unified_response_node
from chatbot.states.state import LangGraphState


@pytest.mark.asyncio
async def test_uses_existing_response_type_if_set_by_tool():
    state = LangGraphState(
        response_type="apply_document",
        final_response="적용 완료",
        messages=[HumanMessage(content="적용해줘")],
    )
    result = await unified_response_node(state)
    assert result["response_type"] == "apply_document"
    assert result["final_response"] == "적용 완료"


@pytest.mark.asyncio
async def test_falls_back_to_general_chat_when_no_tool_called():
    state = LangGraphState(
        response_type="",
        final_response=None,
        messages=[
            HumanMessage(content="안녕"),
            AIMessage(content="안녕하세요. 무엇을 도와드릴까요?"),
        ],
    )
    result = await unified_response_node(state)
    assert result["response_type"] == "general_chat"
    assert "안녕" in result["final_response"]
```

- [ ] **Step 2: 테스트 실행해서 실패 확인**

Run: `pytest test/test_unified_response_node.py -v`
Expected: ModuleNotFoundError

- [ ] **Step 3: 구현**

```python
# chatbot/nodes/unified_response_node.py
"""
도구 결과 + dispatcher 최종 AIMessage 를 정리해 응답 페이로드 구성.

- 도구가 Command 로 response_type/final_response 를 이미 세팅했으면 그대로 사용
- 도구 호출 없이 dispatcher 가 직접 AIMessage 로 응답했으면 general_chat 으로 분류
- title 생성은 별도 단계에서 (또는 backend) — 여기선 패스
"""
from langchain_core.messages import AIMessage
from chatbot.states.state import LangGraphState


async def unified_response_node(state: LangGraphState) -> dict:
    if state.response_type:
        # 도구가 이미 세팅한 경우. 그대로 사용.
        return {
            "response_type": state.response_type,
            "final_response": state.final_response,
        }

    # 도구 호출 없이 dispatcher 가 직접 응답한 경우 → general_chat
    last_ai = None
    for m in reversed(state.messages or []):
        if isinstance(m, AIMessage):
            last_ai = m
            break

    text = ""
    if last_ai is not None:
        text = (last_ai.content or "").strip() if isinstance(last_ai.content, str) else ""

    return {
        "response_type": "general_chat",
        "final_response": text or "응답을 생성하지 못했습니다.",
    }
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `pytest test/test_unified_response_node.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add chatbot/nodes/unified_response_node.py test/test_unified_response_node.py
git commit -m "feat(nodes): unified_response_node 신설"
```

---

## Task 8: unified_workflow.py StateGraph 배선

**Files:**
- Create: `chatbot/workflows/unified_workflow.py`
- Test: `test/test_unified_workflow_compile.py`

- [ ] **Step 1: 컴파일 테스트 작성**

```python
# test/test_unified_workflow_compile.py
def test_unified_workflow_compiles_and_has_expected_nodes():
    from chatbot.workflows.unified_workflow import app
    # 컴파일 가능 + 핵심 노드들 존재 확인
    graph = app.get_graph()
    node_names = set(graph.nodes.keys())
    expected = {
        "filtering",
        "domain_guard",
        "style_intent",
        "dispatcher_agent",
        "tool_node",
        "unified_response_node",
        "ban_check",
    }
    assert expected.issubset(node_names), f"missing: {expected - node_names}"
```

- [ ] **Step 2: 테스트 실행해서 실패 확인**

Run: `pytest test/test_unified_workflow_compile.py -v`
Expected: ModuleNotFoundError

- [ ] **Step 3: unified_workflow.py 구현**

```python
# chatbot/workflows/unified_workflow.py
"""
통합 LangGraph — show-gy 챗봇.

구조:
  START → filtering → domain_guard → style_intent
        → dispatcher_agent ⇌ tool_node
        → unified_response_node → ban_check → END
"""
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode

from chatbot.states.state import LangGraphState
from chatbot.workflows.redis_saver_config import checkpointer

# 정책 노드들 (기존 코드 재사용)
from chatbot.nodes.rule_node import (
    f_word_filter_node,
    style_intent_node,
    ban_check_node,
)
from chatbot.nodes.domain_guard_node import domain_guard_node
from chatbot.nodes.unified_response_node import unified_response_node

# Agent + 도구
from chatbot.agents.dispatcher_agent import dispatcher_agent, MAX_DISPATCHER_ITER
from chatbot.agents.tools import TOOLS


# 도메인 가드 라우터 — domain_in_scope=False 면 reject 응답으로 바로 점프
def _after_domain_guard(state: LangGraphState) -> str:
    if not state.domain_in_scope:
        # filtering 단계에서 욕설/금칙어 차단된 케이스도 여기로 옴
        return "unified_response_node_reject"
    return "style_intent"


def _domain_reject_node(state: LangGraphState) -> dict:
    return {
        "response_type": "exception",
        "final_response": (
            "죄송합니다. SHOW-GY는 문서 분석/요약/편집 전용 어시스턴트입니다. "
            "문서 작업과 관련된 요청을 해 주세요."
        ),
    }


# dispatcher → tool_node or unified_response_node 분기
def _after_dispatcher(state: LangGraphState) -> str:
    if (state.dispatcher_iterations or 0) >= MAX_DISPATCHER_ITER:
        return "unified_response_node"
    last = state.messages[-1] if state.messages else None
    tool_calls = getattr(last, "tool_calls", None) if last else None
    if tool_calls:
        return "tool_node"
    return "unified_response_node"


graph = StateGraph(LangGraphState)

graph.add_node("filtering", f_word_filter_node)
graph.add_node("domain_guard", domain_guard_node)
graph.add_node("style_intent", style_intent_node)
graph.add_node("dispatcher_agent", dispatcher_agent)
graph.add_node("tool_node", ToolNode(TOOLS))
graph.add_node("unified_response_node", unified_response_node)
graph.add_node("unified_response_node_reject", _domain_reject_node)
graph.add_node("ban_check", ban_check_node)

graph.add_edge(START, "filtering")
graph.add_edge("filtering", "domain_guard")
graph.add_conditional_edges(
    "domain_guard",
    _after_domain_guard,
    {
        "style_intent": "style_intent",
        "unified_response_node_reject": "unified_response_node_reject",
    },
)
graph.add_edge("style_intent", "dispatcher_agent")
graph.add_conditional_edges(
    "dispatcher_agent",
    _after_dispatcher,
    {
        "tool_node": "tool_node",
        "unified_response_node": "unified_response_node",
    },
)
# tool_node 가 Command(goto=...) 를 반환하면 그곳으로, 아니면 dispatcher 로 복귀
graph.add_edge("tool_node", "dispatcher_agent")
graph.add_edge("unified_response_node", "ban_check")
graph.add_edge("unified_response_node_reject", "ban_check")
graph.add_edge("ban_check", END)

app = graph.compile(checkpointer=checkpointer)
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `pytest test/test_unified_workflow_compile.py -v`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add chatbot/workflows/unified_workflow.py test/test_unified_workflow_compile.py
git commit -m "feat(workflows): unified_workflow StateGraph 배선"
```

---

## Task 9: sevice.py 교체

L0 키워드 라우팅 / `_dispatch_simple` / `_get_prior_messages` / `_append_simple_history` 호출을 모두 제거하고, `langgraph_app` 을 unified_workflow 로 교체. `chatbot_request` 함수가 `langgraph_app.ainvoke` 한 줄로 단순화됨.

**Files:**
- Modify: `chatbot/sevice.py`
- Test: `test/test_sevice_chatbot_request.py`

- [ ] **Step 1: 회귀 테스트 작성 (스모크)**

```python
# test/test_sevice_chatbot_request.py
import pytest
from unittest.mock import patch, AsyncMock
from chatbot.sevice import chatbot_request
from schemas.schema import ChatRequest


@pytest.mark.asyncio
async def test_chatbot_request_routes_through_unified_workflow():
    fake_state = {
        "response_type": "general_chat",
        "final_response": "안녕하세요",
        "messages": [],
    }
    with patch(
        "chatbot.sevice.langgraph_app.ainvoke",
        new=AsyncMock(return_value=fake_state),
    ):
        req = ChatRequest(action="first", query="안녕", thread_id="test-thread")
        resp = await chatbot_request(db=None, redis_client=None, request=req)
    assert resp.status == "success"
    assert resp.response_type == "general_chat"
```

- [ ] **Step 2: 테스트 실행해서 실패 확인 (기존 sevice.py 의 코드가 unified 통과 X)**

Run: `pytest test/test_sevice_chatbot_request.py -v`
Expected: FAIL (현재 sevice.py 가 simple_handlers 분기를 거치므로 unified_workflow.ainvoke 까지 안 감)

- [ ] **Step 3: sevice.py 의 import 교체**

`chatbot/sevice.py` 상단:

```python
# 기존:
# from chatbot.workflows.workflow import app as langgraph_app
# 새로:
from chatbot.workflows.unified_workflow import app as langgraph_app
```

- [ ] **Step 4: chatbot_request 함수 단순화**

`chatbot/sevice.py` 의 `async def chatbot_request(db, redis_client, request: ChatRequest):` 함수 body 를 다음으로 완전 교체. 기존 L0 키워드 매칭 / _dispatch_simple / _is_main_workflow_query / _is_flexible_document_query / classify_intent 호출 / _APPLY_LAST_KEYWORDS 분기 / first_action / selection_main_topic / edit_document / exception 직접 호출 코드는 모두 제거 (해당 함수들 자체는 보존, 외부에서 안 부름):

```python
async def chatbot_request(db, redis_client, request: ChatRequest):
    import time
    from chatbot.metrics import track_action, track_workflow_node
    from chatbot.handlers.simple_handlers import extract_text_from_delta

    config = {
        "configurable": {
            "thread_id": request.thread_id or "",
            "redis_client": redis_client,
            "db": db,
        }
    }

    if not request.action:
        raise ActionError()

    track_action(request.action)
    _start = time.time()

    # 사용자 입력을 통합 그래프에 그대로 던진다. 라우팅은 그래프 안의 dispatcher_agent 가 결정.
    document_text = extract_text_from_delta(request.delta_document) or (request.document or "")
    initial_state = {
        "query": request.query or "",
        "document": document_text,
        "messages": [HumanMessage(content=request.query or "")],
        "action": request.action,
        "response_type": "",
        "final_response": None,
        "selected_topic_id": getattr(request, "selected_topic_id", "") or "",
        "selected_negative_id": getattr(request, "selected_negative_id", "") or "",
        "style_profile": getattr(request, "style_profile", None) or "",
        "ban_word_list": getattr(request, "ban_word_list", None) or [],
        "ban_context": getattr(request, "ban_context", None),
        "team_rule": getattr(request, "team_rule", None) or {},
        "dispatcher_iterations": 0,
    }
    final_state = await langgraph_app.ainvoke(initial_state, config=config)

    track_workflow_node(f"action_{request.action}", time.time() - _start)

    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state

    return LLMResponse(
        status="success",
        response_type=response_type,
        data=state_data,
        message=None,
        title=state_data.get("ai_generated_title") if isinstance(state_data, dict) else None,
    )
```

- [ ] **Step 5: 테스트 통과 확인**

Run: `pytest test/test_sevice_chatbot_request.py -v`
Expected: 1 passed

- [ ] **Step 6: 전체 단위 테스트 통과 확인**

Run: `pytest test/ -v -k "not integration"`
Expected: all green (이번 plan 으로 추가된 모든 단위 테스트)

- [ ] **Step 7: Commit**

```bash
git add chatbot/sevice.py test/test_sevice_chatbot_request.py
git commit -m "feat(sevice): chatbot_request 를 unified_workflow 로 단일화 (L0 라우팅 제거)"
```

---

## Task 10: 수동 통합 검증 시나리오

`pytest` 가 아니라 실제 챗봇을 띄우고 검증. 각 시나리오마다 AI 서버 로그를 확인해서 어느 도구가 호출됐는지 검증.

**Pre-requisite:**
- AI 서버 8001 재시작 (변경 반영)
- frontend 5173 동작 중
- 같은 thread_id 로 시나리오 묶음 진행

- [ ] **Step 1: AI 서버 재시작**

```bash
# 기존 백그라운드 AI 프로세스 stop 후
cd /Users/yongmin/Desktop/캡스톤_개발/show-gy-AI && source venv/bin/activate && uvicorn main:app --host 127.0.0.1 --port 8001 > /tmp/showgy-ai.log 2>&1 &
until curl -sf http://127.0.0.1:8001/docs -o /dev/null; do sleep 1; done && echo "AI ready"
```

- [ ] **Step 2: 시나리오 S1 (자유 평가) — flex_document_tool 호출 확인**

frontend 에서 입력: "이 문서 보완할 부분 알려줘"
기대:
- 챗봇 응답: 보완 제안 텍스트 (마크다운 형태)
- AI 로그에서 `flex_document_tool` 호출 흔적 확인 가능

확인: `tail -50 /tmp/showgy-ai.log | grep -i tool`

- [ ] **Step 3: 시나리오 S2 (적용 흐름) — apply_last_suggestion_tool + revised_document 적용**

frontend 에서 같은 세션에 후속 입력: "그대로 적용해줘"
기대:
- 채팅창: 짧은 explain 메시지
- Quill 본문: 보완된 전체 문서로 교체
- response_type=apply_document

- [ ] **Step 4: 시나리오 S10 (1단계 회귀 — "분석" 단독 발화)**

frontend 에서: "장단점 분석해줘"
기대:
- flex_document_tool 호출 (NOT generate_topics_tool)
- 응답 시간 < 10초
- 자유 평가 텍스트 응답

확인: 로그에서 `generate_topics_tool` 흔적이 없어야 함. `flex_document_tool` 만 호출.

- [ ] **Step 5: 시나리오 S8 (도메인 가드 — 잡담 거절)**

frontend 에서: "오늘 서울 날씨 어때?"
기대:
- reject_out_of_scope_tool 호출
- response_type=exception
- 거절 메시지

- [ ] **Step 6: 시나리오 S6/S7 (명시적 주제문 → 부정문 → 편집)**

frontend 에서: "주제문 5개 추출해줘"
기대:
- generate_topics_tool 호출 (검색 API 다 도는 흐름)
- response_type=selection_main_topic
- 주제문 5개 카드

이어서 사용자가 주제문 선택 (frontend UI) →
- dispatcher_agent 가 find_negatives_tool 호출
- response_type=selection_negative_sentence

이어서 부정문 선택 →
- edit_negatives_tool 호출
- response_type=final_edit

- [ ] **Step 7: 새로고침 호환 확인**

frontend 새로고침 → 채팅 히스토리 복원이 정상 (raw dict 표시 없음).

- [ ] **Step 8: 검증 완료 후 최종 commit (코드 변경 없으면 skip)**

```bash
# 시나리오 진행 중 자잘한 prompt 수정이 있었다면 한 번에 commit
git status
# 변경이 있으면:
git add -p
git commit -m "fix(agents): 시나리오 검증 후 prompt/threshold 미세 조정"
```

---

## Task 11: dead code 정리 (다음 PR, 본 plan 범위 아님)

본 PR 범위 밖. 시나리오 검증이 충분히 안정화된 다음 별도 PR 에서:
- `chatbot/workflows/workflow.py` 삭제 (기존 메인 그래프)
- `chatbot/nodes/route.py` 삭제 (기존 dispatcher_router)
- `chatbot/sevice.py` 의 `first_action` / `selection_main_topic` / `selection_negative_topic` / `edit_document` / `exception` / `_get_prior_messages` / `_append_simple_history` / `_extract_ai_text_for_history` 함수 제거
- `chatbot/handlers/simple_handlers.py` 의 `classify_intent` 함수 제거 (intent 분류기 미사용)
- L0 키워드 상수 (`_LEADER_STYLE_KEYWORDS`, `_APPLY_LAST_KEYWORDS`) — 도구 description 에 흡수됐는지 확인 후 제거

이번 PR 에는 포함 안 함. 롤백 안전 카드.
