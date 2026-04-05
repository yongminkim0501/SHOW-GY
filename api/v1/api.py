from fastapi import APIRouter

from api.v1.endpoints import llm

router = APIRouter()
router.include_router(llm.router)