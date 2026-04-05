from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.v1.api import router as router_v1
from core.config import settings

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router_v1, prefix = settings.API_V1_STR)