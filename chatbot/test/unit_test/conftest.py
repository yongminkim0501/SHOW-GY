import pytest
from unittest.mock import AsyncMock


# ──────────────────────────────────────────────
# 공통 fixture
# ──────────────────────────────────────────────

@pytest.fixture
def mock_redis():
    return AsyncMock()


@pytest.fixture
def mock_config(mock_redis):
    """LangGraph 노드에 넘기는 RunnableConfig mock."""
    return {"configurable": {"redis_client": mock_redis}}


@pytest.fixture
def sample_google_links():
    return [
        "https://example.com/google-1",
        "https://example.com/google-2",
        "https://example.com/google-3",
        "https://example.com/google-4",
        "https://example.com/google-5",
    ]


@pytest.fixture
def sample_naver_links():
    return [
        "https://example.com/naver-1",
        "https://example.com/google-2",  # google과 중복
        "https://example.com/naver-3",
        "https://example.com/naver-4",
        "https://example.com/naver-5",
    ]


@pytest.fixture
def sample_jina_crawl_results():
    """Jina Reader가 반환하는 원본 포맷."""
    return [
        {"title": f"제목{i}", "content": f"본문 내용 {i}" * 50, "url": f"https://example.com/{i}", "description": f"설명{i}"}
        for i in range(1, 7)
    ]


@pytest.fixture
def sample_doc_contents():
    """get_data_in_jina_list 이후 가공된 content 리스트."""
    return [
        f"본문 내용 {i}" * 50
        for i in range(1, 7)
    ]


@pytest.fixture
def sample_rerank_results():
    """Jina Reranker API 응답 형식."""
    return [
        {"index": 2, "score": 0.95},
        {"index": 0, "score": 0.87},
        {"index": 4, "score": 0.72},
        {"index": 1, "score": 0.65},
    ]


@pytest.fixture
def sample_document_sentences():
    return ["첫 번째 문장입니다.", "두 번째 문장입니다.", "세 번째 문장입니다."]


@pytest.fixture
def sample_topic_response():
    """LLM이 생성하는 주제문 응답."""
    return [
        {"topic": "인공지능 기술의 발전과 사회적 영향"},
        {"topic": "머신러닝 알고리즘의 최적화 방법론"},
        {"topic": "자연어 처리 기술의 현재와 미래"},
        {"topic": "딥러닝 모델의 효율적 학습 전략"},
        {"topic": "AI 윤리와 규제에 대한 글로벌 동향"},
    ]
