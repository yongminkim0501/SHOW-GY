from core.config import settings


def _build_models():
    """LLM_PROVIDER에 따라 Groq 또는 Gemini 모델 인스턴스 생성."""
    provider = (settings.LLM_PROVIDER or "groq").lower()

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        api_key = settings.EFFECTIVE_GOOGLE_API_KEY
        if not api_key:
            raise RuntimeError(
                "Gemini 사용에는 GOOGLE_API_KEY 또는 GOOGLE_SEARCH_API_KEY가 필요합니다."
            )

        heavy = ChatGoogleGenerativeAI(
            model=settings.GEMINI_HEAVY_MODEL,
            google_api_key=api_key,
            temperature=0,
        )
        fast = ChatGoogleGenerativeAI(
            model=settings.GEMINI_LIGHT_MODEL,
            google_api_key=api_key,
            temperature=0,
        )
        return heavy, fast

    # 기본: Groq
    from langchain_groq import ChatGroq

    heavy = ChatGroq(model=settings.GROQ_HEAVY_MODEL, temperature=0)
    fast = ChatGroq(model=settings.GROQ_LIGHT_MODEL, temperature=0)
    return heavy, fast


heavy_model, fast_model = _build_models()