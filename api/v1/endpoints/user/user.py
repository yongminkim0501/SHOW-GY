from sqlalchemy.orm import Session

from fastapi import APIRouter, status, Depends
from schemas.schema import UserCreate

from database.mariadb_session import get_db
from service.User.user_service import UserService

router = APIRouter(tags=["사용자"])

@router.post("/user", response_model=UserCreate, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate, db: Session = Depends(get_db)):
    UserService.create_user(db, user)
    return user