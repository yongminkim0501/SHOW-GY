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


@pytest.mark.asyncio
async def test_first_turn_short_query_long_document_passes_permissive():
    # 첫 턴 + 도메인 키워드 없음 + 충분한 문서 + 적당한 쿼리 → 통과 (rule #3)
    s = LangGraphState(
        query="응 그래",  # 키워드 없음, 길이 >= 2
        document="A" * 200,  # >= 100
        messages=[],
    )
    result = await domain_guard_node(s)
    assert result["domain_in_scope"] is True


@pytest.mark.asyncio
async def test_first_turn_document_below_min_length_blocked():
    # 첫 턴 + 키워드 없음 + 문서 99자 (임계값 미만) → 차단
    s = LangGraphState(
        query="응 그래",
        document="A" * 99,
        messages=[],
    )
    result = await domain_guard_node(s)
    assert result["domain_in_scope"] is False
