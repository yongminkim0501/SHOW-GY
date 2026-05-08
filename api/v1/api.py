from fastapi import APIRouter

from api.v1.endpoints import llm, admin_router

router = APIRouter()
router.include_router(llm.router)
router.include_router(admin_router.router, prefix="/admin", tags=["Admin"])