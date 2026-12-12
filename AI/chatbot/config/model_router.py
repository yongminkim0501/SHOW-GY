from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

from core.config import settings

try:
    from langchain_anthropic import ChatAnthropic
except ImportError:  # pragma: no cover - dependency is only needed when anthropic backend is selected.
    ChatAnthropic = None


SUPPORTED_BACKENDS = {"groq", "openai", "internal", "gemini", "anthropic", "claude"}

TASK_BACKEND_FIELDS = {
    "default_fast": "MODEL_BACKEND_DEFAULT_FAST",
    "default_heavy": "MODEL_BACKEND_DEFAULT_HEAVY",
    "decision": "MODEL_BACKEND_DECISION",
    "search_query": "MODEL_BACKEND_SEARCH_QUERY",
    "main_topic": "MODEL_BACKEND_MAIN_TOPIC",
    "negative_selection": "MODEL_BACKEND_NEGATIVE_SELECTION",
    "edit": "MODEL_BACKEND_EDIT",
    "edit_fallback": "MODEL_BACKEND_EDIT_FALLBACK",
    "editor_delta": "MODEL_BACKEND_EDITOR_DELTA",
    "flex_document": "MODEL_BACKEND_FLEX_DOCUMENT",
    "title": "MODEL_BACKEND_TITLE",
    "html_render": "MODEL_BACKEND_HTML_RENDER",
    "exception": "MODEL_BACKEND_EXCEPTION",
}

TASK_MODEL_FIELDS = {
    "default_fast": "MODEL_NAME_DEFAULT_FAST",
    "default_heavy": "MODEL_NAME_DEFAULT_HEAVY",
    "decision": "MODEL_NAME_DECISION",
    "search_query": "MODEL_NAME_SEARCH_QUERY",
    "main_topic": "MODEL_NAME_MAIN_TOPIC",
    "negative_selection": "MODEL_NAME_NEGATIVE_SELECTION",
    "edit": "MODEL_NAME_EDIT",
    "edit_fallback": "MODEL_NAME_EDIT_FALLBACK",
    "editor_delta": "MODEL_NAME_EDITOR_DELTA",
    "flex_document": "MODEL_NAME_FLEX_DOCUMENT",
    "title": "MODEL_NAME_TITLE",
    "html_render": "MODEL_NAME_HTML_RENDER",
    "exception": "MODEL_NAME_EXCEPTION",
}


class ModelRoutingError(RuntimeError):
    pass


def _setting_value(name: str) -> str:
    return (getattr(settings, name, "") or "").strip()


def _default_model_for_backend(task: str, backend: str) -> str:
    if backend == "groq":
        if task == "default_heavy":
            return settings.GROQ_HEAVY_MODEL
        return settings.GROQ_LIGHT_MODEL

    if backend == "gemini":
        if task == "default_heavy":
            return settings.GEMINI_HEAVY_MODEL
        return settings.GEMINI_LIGHT_MODEL

    if backend == "openai":
        if task == "title":
            return settings.OPENAI_MINI_MODEL
        return settings.OPENAI_CHAT_MODEL

    if backend in {"anthropic", "claude"}:
        if task in {"default_heavy", "main_topic", "negative_selection", "edit", "html_render", "flex_document"}:
            return settings.ANTHROPIC_HEAVY_MODEL
        return settings.ANTHROPIC_LIGHT_MODEL

    if backend == "internal":
        return settings.INTERNAL_MODEL_NAME or settings.LIGHT_MODEL

    raise ModelRoutingError(f"지원하지 않는 모델 백엔드입니다: {backend}")


def get_task_backend(task: str) -> str:
    backend_field = TASK_BACKEND_FIELDS.get(task, "")
    backend = _setting_value(backend_field) if backend_field else ""
    if not backend:
        backend = settings.MODEL_BACKEND_DEFAULT
    backend = backend.lower()
    if backend == "claude":
        backend = "anthropic"

    if backend not in SUPPORTED_BACKENDS:
        raise ModelRoutingError(f"{task} 태스크의 백엔드가 올바르지 않습니다: {backend}")
    return backend


def get_task_model_name(task: str, backend: str | None = None) -> str:
    backend = backend or get_task_backend(task)
    model_field = TASK_MODEL_FIELDS.get(task, "")
    override = _setting_value(model_field) if model_field else ""
    if override:
        return override
    return _default_model_for_backend(task, backend)


@lru_cache(maxsize=32)
def get_chat_model(task: str, temperature: float = 0.0):
    backend = get_task_backend(task)
    model_name = get_task_model_name(task, backend=backend)

    # streaming=True — astream_events 가 on_chat_model_stream 토큰을 잡아 frontend SSE 로 흘려보냄.
    # ainvoke() 도 내부적으로 streaming 사용하므로 호출부 변경 불필요.
    if backend == "groq":
        return ChatGroq(
            model=model_name,
            temperature=temperature,
            streaming=True,
        )

    if backend == "gemini":
        api_key = settings.EFFECTIVE_GOOGLE_API_KEY
        if not api_key:
            raise ModelRoutingError(
                f"{task} 태스크는 gemini 백엔드로 설정되었지만 GOOGLE_API_KEY/GOOGLE_SEARCH_API_KEY가 모두 비어 있습니다."
            )
        return ChatGoogleGenerativeAI(
            model=model_name,
            temperature=temperature,
            google_api_key=api_key,
            streaming=True,
        )

    if backend == "openai":
        return ChatOpenAI(
            model_name=model_name,
            temperature=temperature,
            api_key=settings.OPEN_AI_API_KEY,
            streaming=True,
        )

    if backend == "anthropic":
        if ChatAnthropic is None:
            raise ModelRoutingError(
                "anthropic 백엔드는 langchain-anthropic 패키지가 필요합니다. requirements.txt를 설치해주세요."
            )
        if not settings.ANTHROPIC_API_KEY:
            raise ModelRoutingError(
                f"{task} 태스크는 anthropic 백엔드로 설정되었지만 ANTHROPIC_API_KEY가 비어 있습니다."
            )
        return ChatAnthropic(
            model=model_name,
            temperature=temperature,
            anthropic_api_key=settings.ANTHROPIC_API_KEY,
            streaming=True,
        )

    if not settings.INTERNAL_MODEL_BASE_URL:
        raise ModelRoutingError(
            f"{task} 태스크는 internal 백엔드로 설정되었지만 INTERNAL_MODEL_BASE_URL이 비어 있습니다."
        )

    return ChatOpenAI(
        model_name=model_name,
        temperature=temperature,
        api_key=settings.INTERNAL_MODEL_API_KEY or "test",
        base_url=settings.INTERNAL_MODEL_BASE_URL,
        streaming=True,
    )


def describe_model_routing() -> dict[str, dict[str, str]]:
    snapshot: dict[str, dict[str, str]] = {}
    for task in TASK_BACKEND_FIELDS:
        backend = get_task_backend(task)
        snapshot[task] = {
            "backend": backend,
            "model": get_task_model_name(task, backend=backend),
        }
    return snapshot
