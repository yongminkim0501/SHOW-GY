from http.client import HTTPException

from sqlalchemy.orm import Session
from fastapi import APIRouter, status, Request, Depends

from models import User
from schemas.schema import UserCreate
from database.mariadb_session import get_db

router = APIRouter(tags=["사용자"])

@router.post("/user", response_model = UserCreate, status_code = status.HTTP_201_CREATED)
async def create_user(
        user: UserCreate,
        request: Request,
        db: Session = Depends(get_db)
):
    try:
        user_data = user.model_dump()
        db_user = User(**user_data)
        db.add(db_user)
        db.commit()
        db.refresh(db_user)

        return user
    except Exception as e:
        db.rollback()
        print(f"error : {e}")
        raise HTTPException(
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"사용자 생성 실패: {str(e)}"
        )