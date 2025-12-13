from fastapi import APIRouter

from api.v1.endpoints.business_router.user import auth, user

router = APIRouter()
router.include_router(user.router)
router.include_router(auth.router)