from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.v1.api import router as router_v1
from core.config import settings
from middleware.token_authorization_middleware import JWTAuthorizationMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        '*'
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(JWTAuthorizationMiddleware)

app.include_router(router_v1, prefix = settings.API_V1_STR)