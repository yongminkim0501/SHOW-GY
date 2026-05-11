import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from api.v1.api import router as router_v1
from core.config import settings
from middleware.prometheus_middleware import PrometheusMiddleware
from chatbot.workflows.redis_saver_config import checkpointer

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # AsyncRedisSaver의 인덱스 생성 등 1회성 초기화. MemorySaver 폴백에는 asetup 없음.
    asetup = getattr(checkpointer, "asetup", None)
    if callable(asetup):
        try:
            await asetup()
        except Exception as e:
            logger.warning(
                f"[startup] checkpointer asetup 실패 (계속 진행): "
                f"{type(e).__name__}: {e}"
            )
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(PrometheusMiddleware)

app.include_router(router_v1, prefix = settings.API_V1_STR)

metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)
