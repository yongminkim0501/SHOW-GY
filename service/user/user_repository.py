from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from typing import Optional

from core.exceptions import (
    DatabaseIntegrityError,
    UserFailDelete,
    UserFailUpdate,
    UserRePasswordFail,
)
from core.profile_path import delete_file, delete_temp_file, save_profile_image, save_temp_image
from core.security import hash_password
from models import User, ProfileImage
from schemas.schema_base import ResponseStatus
from schemas.user_schema import (
    UserCreateResponse,
    UserDeleteResponse,
    UserDeleteResponseData,
    UserRePassword,
    UserUpdateResponse,
)

class UserCRUD:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def temp_profile(self, file_content, temp_name):
        try:
            temp_path = save_temp_image(file_content = file_content, file_name = temp_name)
            return temp_path
        except Exception:
            raise

    async def save_profile_image_path(self, file_content, file_name: str, user_id: str, before_file_path: str):
        try:
            file_path = save_profile_image(file_content=file_content, user_id=user_id, file_name=file_name)
            result = await self.db.execute(
                select(ProfileImage).where(ProfileImage.user_id == user_id)
            )
            existing_profile = result.scalars().first()
            if existing_profile:
                existing_profile.file_path = file_path
            else:
                new_profile_image = ProfileImage(
                    user_id=user_id,
                    file_path=file_path
                )
                self.db.add(new_profile_image)

            await self.db.commit()
            if existing_profile and before_file_path:
                delete_file(before_file_path)
            delete_temp_file(file_name=file_name)
            return file_path

        except Exception as e:
            await self.db.rollback()
            raise e

    async def get_profile_image_path(self, user_id: str)->str:
        stmt = select(ProfileImage.profile_file_path).where(ProfileImage.user_id == user_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_by_email(self, email: str) -> Optional[User]:
        stmt = select(User).where(User.email == email)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_by_user_id(self, user_id: str) -> Optional[User]:
        stmt = select(User).where(User.user_id == user_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def set_user(self, user_data: dict, hashed_pw: str):
        try:
            db_user = User(**user_data, hashed_pw=hashed_pw)
            self.db.add(db_user)
            await self.db.commit()
            await self.db.refresh(db_user)
            return UserCreateResponse(
                status=ResponseStatus.SUCCESS,
                data=db_user
            )
        except Exception as e:
            await self.db.rollback()
            # IntegrityError 등 구체적인 에러 처리는 필요 시 추가
            raise DatabaseIntegrityError(detail=str(e))

    async def update_user(self, update_data: dict, cur_user: User):
        if "user_pw" in update_data and update_data["user_pw"]:
            update_data["hashed_pw"] = hash_password(update_data["user_pw"])
            del update_data["user_pw"]

        for key, value in update_data.items():
            setattr(cur_user, key, value)

        try:
            await self.db.commit()
            await self.db.refresh(cur_user)
            return UserUpdateResponse(
                status=ResponseStatus.SUCCESS,
                data=cur_user
            )
        except Exception as e:
            await self.db.rollback()
            raise UserFailUpdate(detail=str(e))

    async def delete_user(self, user_id: str):
        try:
            # 먼저 객체를 조회 (Identity Map에 로드)
            user = await self.get_by_user_id(user_id)
            if not user:
                raise UserFailDelete(detail="User not found")

            await self.db.delete(user)
            await self.db.commit()
            
            return UserDeleteResponse(
                status=ResponseStatus.SUCCESS,
                data=UserDeleteResponseData(
                    user_id=user_id
                )
            )
        except Exception as e:
            await self.db.rollback()
            raise UserFailDelete(detail=str(e))

    async def re_password_edit(self, user: User, user_pw: str):
        user.hashed_pw = hash_password(user_pw)
        try:
            await self.db.commit()
            return UserRePassword(
                status=ResponseStatus.SUCCESS
            )
        except Exception as e:
            await self.db.rollback()
            raise UserRePasswordFail(detail=str(e))