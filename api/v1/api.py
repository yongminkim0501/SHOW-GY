from fastapi import APIRouter
from api.v1.endpoints.business_router.user import auth, user
from api.v1.endpoints.business_router import document 

router = APIRouter()

router.include_router(user.router)
router.include_router(auth.router)

# Document 관련 라우터 추가
router.include_router(document.router, prefix="/document", tags=["Document"])