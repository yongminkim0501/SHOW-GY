
from fastapi import APIRouter

from api.v1.endpoints.user import (
    user, auth
)

router = APIRouter()
router.include_router(user.router)
router.include_router(auth.router)