from fastapi import APIRouter

from chatbot.config.model_router import describe_model_routing
from core.config import settings

router = APIRouter()


@router.get("/routing-snapshot")
async def get_routing_snapshot():
    """모델 라우팅 현재 상태 + 환경 요약.
    백엔드의 admin 라우터에서 호출. 자체적으로는 사설망 가정 (인증 없음).
    spec: docs/superpowers/specs/2026-05-06-admin-phase1-monitoring-design.md
    """
    return {
        "status": "success",
        "data": {
            "routing": describe_model_routing(),
            "env": {
                "LLM_PROVIDER": settings.LLM_PROVIDER,
                "MODEL_BACKEND_DEFAULT": settings.MODEL_BACKEND_DEFAULT,
                "has_groq_key": bool(getattr(settings, "GROQ_API_KEY", "")),
                "has_openai_key": bool(getattr(settings, "OPEN_AI_API_KEY", "")),
                "has_google_key": bool(getattr(settings, "EFFECTIVE_GOOGLE_API_KEY", "")),
                "has_anthropic_key": bool(getattr(settings, "ANTHROPIC_API_KEY", "")),
            },
        },
    }
