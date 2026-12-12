from fastapi import APIRouter

from api.v1.endpoints.business_router.chatbot import call
from api.v1.endpoints.business_router.user import auth, user, ban
from api.v1.endpoints.business_router.document import document_router
from api.v1.endpoints.business_router.team import team_rule
from api.v1.endpoints.admin import admin_router

router = APIRouter()

router.include_router(user.router, prefix="/user", tags=["사용자"])
router.include_router(auth.router, prefix="/auth", tags=["인증"])
router.include_router(call.router, prefix="/chatbot", tags=["챗봇"])
router.include_router(ban.router, prefix="/ban", tags=["차단"])
router.include_router(document_router.router, prefix="/document", tags=["Document"])
router.include_router(team_rule.router, prefix="/team", tags=["팀 규칙"])
router.include_router(admin_router.router, prefix="/admin", tags=["Admin"])
