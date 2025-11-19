from starlette.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status
from typing import Optional

from models import User, Team, UserTeam
from schemas.schema import UserCreate, UserResponse, UserLoginResponse, UserUpdate
from service.jwt.token_generate import new_token_generate, jwt_decode_response
from service.oauth.hash_oauth import hash_password, verify_password, generate_code_user_id
from service.redis.redis_service import save_refresh_redis, delete_refresh_redis


class UserCRUD:
    def __init__(self, db: Session):
        self.db = db
    def participate_team_by_team_code(self, team_code : str, user_id : str):
        find_team = self.db.query(Team).filter(Team.team_id == team_code).first()
        try:
            if find_team is not None:
                db_user_team = UserTeam(
                    user_id = user_id,
                    team_id = team_code,
                    leader = False
                )
                self.db.add(db_user_team)
                self.db.commit()
                self.db.refresh(db_user_team)
            return {
                "success": True,
                "detail": "팀 참가에 성공하였습니다."
            }
        except Exception as e:
            self.db.rollback()
            return {
                "success": False,
                "detail": "팀 코드로 팀을 찾지 못했습니다."
            }
    def generate_team_code(self, team_name: str, user_id:str):
        team_code = generate_code_user_id(user_id = user_id)
        try:
            db_team = Team(
                team_id = team_code,
                team_name = team_name
            )
            db_team_user = UserTeam(
                user_id = user_id,
                team_id = team_code,
                leader = True
            )
            self.db.add(db_team)
            self.db.add(db_team_user)
            self.db.commit()
            self.db.refresh(db_team)
            self.db.refresh(db_team_user)

            return {
                "status": "success",
                "data" : team_code,
                "message": "팀 생성에 성공하였습니다."
            }
        except Exception as e:
            self.db.rollback()
            return {
                "status": "success",
                "message" : f"팀 생성에 실패했습니다. error : {str(e)}"
            }

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()

    def get_by_user_id(self, user_id: str)-> Optional[User]:
        return self.db.query(User).filter(User.user_id == user_id).first()

    def check_user_exits(self, user_id: str):
        return self.db.query(User).filter(User.user_id == user_id).first() is not None

    def login_user(self, user_id: str, user_pw: str)->UserLoginResponse:
        current_user = self.get_by_user_id(user_id)

        if not current_user:
            raise HTTPException(status_code=401, detail="사용자를 찾을 수 없습니다")

        if not verify_password(user_pw, current_user.hashed_pw):
            raise HTTPException(status_code=401, detail="비밀번호가 일치하지 않습니다")

        access_token = new_token_generate(sub = user_id, expires_minutes= 30, type ="access")
        refresh_token = new_token_generate(sub = user_id, expires_minutes = 10080, type="refresh")

        save_refresh_redis(token=refresh_token, user_id = user_id) # 만료 시간은 default로 처리

        return UserLoginResponse(
            user_id=current_user.user_id,
            nickname=current_user.nickname,
            register_date=current_user.register_date,
            access_token = access_token,
            refresh_token = refresh_token,
            token_type = "bearer"
        )

    def create_user(self, user: UserCreate) -> UserResponse:
        if self.check_user_exits(user.user_id):
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "이미 등록된 회원"
            )
        try:
            hashed_password = hash_password(user.user_pw)
            user_data = user.model_dump(exclude={'user_pw'})
            db_user = User(**user_data, hashed_pw=hashed_password)
            self.db.add(db_user)
            self.db.commit()
            self.db.refresh(db_user)

            return UserResponse(
                user_id = db_user.user_id,
                nickname=db_user.nickname,
                register_date = db_user.register_date
            )

        except IntegrityError:
            self.db.rollback()
            raise HTTPException(
                status_code = status.HTTP_400_BAD_REQUEST,
                detail = "데이터 무결성 오류"
            )
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail = f"사용자 생성 실패 : {str(e)}"
            )

    def update_user(self, user: UserUpdate, current_user:dict):
        cur_user = self.get_by_user_id(current_user["sub"])
        if not cur_user:
            raise HTTPException(status_code = 404, detail="사용자를 찾을 수 없습니다")

        update_data = user.model_dump(exclude_unset = True)

        if "user_pw" in update_data and update_data["user_pw"]:
            update_data["hashed_pw"] = hash_password(update_data["user_pw"])

        for key, value in update_data.items():
            setattr(cur_user, key, value)

        try:
            self.db.commit()
            self.db.refresh(cur_user)
            return UserResponse(
                user_id = cur_user.user_id,
                nickname = cur_user.nickname,
                register_date = cur_user.register_date
            )
        except Exception as e:
            self.db.rollback()
            raise HTTPException(status_code=500, detail=f"업데이트 실패: {str(e)}")

    def logout_user(self, token: str, current_user:dict):
        try:
            payload = jwt_decode_response(token)

            if payload["sub"] != current_user["sub"]:
                raise HTTPException(403, "토큰이 현재 사용자와 맞지 않습니다.")

            delete_refresh_redis(token)

            return JSONResponse(
                status_code = status.HTTP_200_OK,
                content = {
                    "success": True,
                    "message": "로그아웃에 성공하였습니다."
                }
            )
        except Exception as e:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail = "로그아웃에 실패했습니다."
            )
