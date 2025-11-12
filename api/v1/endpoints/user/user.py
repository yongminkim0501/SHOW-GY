from sqlalchemy.orm import Session
from fastapi import APIRouter, status, Depends

from database.mariadb_session import get_db
from service.User.user_service import UserService
from schemas.schema import UserCreate, UserResponse

router = APIRouter(tags=["사용자"])

@router.post("/user", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate, db: Session = Depends(get_db)):
    created_user = UserService.create_user(db, user)
    return created_user
