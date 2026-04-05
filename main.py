from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.exceptions import BaseCustomException
from core.handlers import global_exception_handler
from api.v1.api import router as router_v1
from core.config import settings
from middleware.prometheus_middleware import PrometheusMiddleware
from prometheus_client import make_asgi_app

app = FastAPI()

app.add_exception_handler(BaseCustomException, global_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
#app.add_middleware(PrometheusMiddleware)

app.include_router(router_v1, prefix = settings.API_V1_STR)

metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)