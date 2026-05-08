"""
챗봇 커스텀 Prometheus 메트릭
- 프롬프트별 호출수/지연시간
- 모델별 호출수/토큰수
- 검색 엔트로피/정보이득
- 워크플로우 노드별 지연시간
"""
import time
import math
from contextlib import contextmanager
from prometheus_client import Counter, Histogram, Gauge, Info
from core.config import settings

# --- 프롬프트 메트릭 ---
prompt_call_count = Counter(
    'chatbot_prompt_calls_total',
    'Total prompt invocations',
    ['prompt_name', 'model_name']
)

prompt_latency = Histogram(
    'chatbot_prompt_latency_seconds',
    'Prompt execution latency',
    ['prompt_name', 'model_name'],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0]
)

# --- 모델 메트릭 ---
model_token_count = Counter(
    'chatbot_model_tokens_total',
    'Total tokens used per model',
    ['model_name', 'direction']  # direction: input / output
)

# --- 검색 메트릭 ---
search_call_count = Counter(
    'chatbot_search_calls_total',
    'Search engine calls',
    ['engine']  # google, naver, jina
)

search_result_count = Histogram(
    'chatbot_search_result_count',
    'Number of results returned per search',
    ['engine'],
    buckets=[0, 1, 3, 5, 10, 20, 50]
)

search_entropy = Gauge(
    'chatbot_search_entropy',
    'Shannon entropy of search result relevance scores',
    ['engine']
)

search_information_gain = Gauge(
    'chatbot_search_information_gain',
    'Information gain from search (reranker score improvement)',
    ['session_id']
)

# --- 워크플로우 메트릭 ---
workflow_node_latency = Histogram(
    'chatbot_workflow_node_latency_seconds',
    'Per-node latency in LangGraph workflow',
    ['node_name'],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 5.0, 10.0, 30.0]
)

workflow_action_count = Counter(
    'chatbot_workflow_action_total',
    'Workflow action counts',
    ['action']  # first, selection_main_topic, selection_negative_topic, edit_document
)

# --- 모델/프롬프트 설정 정보 ---
config_info = Info('chatbot_config', 'Current chatbot configuration')
config_info.info({
    'heavy_model': settings.HEAVY_MODEL,
    'light_model': settings.LIGHT_MODEL,
    'api_provider': 'groq',
})


# --- Helper 함수들 ---

@contextmanager
def track_prompt(prompt_name: str, model_name: str):
    """프롬프트 호출 시간 측정 context manager"""
    prompt_call_count.labels(prompt_name=prompt_name, model_name=model_name).inc()
    start = time.time()
    yield
    duration = time.time() - start
    prompt_latency.labels(prompt_name=prompt_name, model_name=model_name).observe(duration)


def track_tokens(model_name: str, input_tokens: int = 0, output_tokens: int = 0):
    """토큰 사용량 기록"""
    if input_tokens:
        model_token_count.labels(model_name=model_name, direction='input').inc(input_tokens)
    if output_tokens:
        model_token_count.labels(model_name=model_name, direction='output').inc(output_tokens)


def track_search(engine: str, result_count: int, scores: list[float] = None):
    """검색 결과 메트릭 기록 + 엔트로피 계산"""
    search_call_count.labels(engine=engine).inc()
    search_result_count.labels(engine=engine).observe(result_count)

    if scores and len(scores) > 0:
        entropy = _shannon_entropy(scores)
        search_entropy.labels(engine=engine).set(entropy)


def track_information_gain(session_id: str, before_score: float, after_score: float):
    """검색/reranking 전후 정보 이득 기록"""
    gain = after_score - before_score
    search_information_gain.labels(session_id=session_id).set(gain)


def track_workflow_node(node_name: str, duration: float):
    """워크플로우 노드 지연시간 기록"""
    workflow_node_latency.labels(node_name=node_name).observe(duration)


def track_action(action: str):
    """워크플로우 액션 카운트"""
    workflow_action_count.labels(action=action).inc()


def _shannon_entropy(scores: list[float]) -> float:
    """Shannon entropy 계산 — 검색 결과 관련도 분포의 불확실성 측정"""
    total = sum(scores)
    if total == 0:
        return 0.0
    probs = [s / total for s in scores if s > 0]
    return -sum(p * math.log2(p) for p in probs if p > 0)
