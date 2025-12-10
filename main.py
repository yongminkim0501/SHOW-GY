from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.exceptions import BaseCustomException
from core.handlers import global_exception_handler
from api.v1.api import router as router_v1
from core.config import settings
from middleware.monitoring_middleware import MonitoringMiddleware
from api.v1.endpoints.monitor.monitoring import admin_router

app = FastAPI()

app.add_exception_handler(BaseCustomException, global_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        '*'
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(MonitoringMiddleware)

app.include_router(router_v1, prefix = settings.API_V1_STR)
app.include_router(admin_router)