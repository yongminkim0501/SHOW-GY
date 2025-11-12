from fastapi import HTTPException, status
from models import User

def user_id_check(db, user):
    existing_user = db.query(User).filter(
        User.user_id == user.user_id
    ).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail = "이미 등록된 회원입니다."
        )
    return True