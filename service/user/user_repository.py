from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, text
from typing import Optional

from core.exceptions import (
    DatabaseIntegrityError,
    ProfileImageNotFound,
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

    async def _ensure_profile_image_table(self):
        # 로컬 SQLite처럼 마이그레이션이 누락된 환경에서도 프로필 API가 바로 동작하도록 보장한다.
        await self.db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS profile_image (
                    user_id VARCHAR(20) PRIMARY KEY,
                    profile_file_path VARCHAR(500)
                )
                """
            )
        )
        await self.db.commit()

    async def _read_file_bytes(self, file_content) -> bytes:
        if isinstance(file_content, bytes):
            return file_content
        if hasattr(file_content, "read"):
            return await file_content.read()
        return bytes(file_content)

    async def temp_profile(self, file_content, temp_name):
        try:
            file_bytes = await self._read_file_bytes(file_content)
            temp_path = save_temp_image(file_content=file_bytes, file_name=temp_name)
            return str(temp_path)
        except Exception:
            raise

    async def save_profile_image_path(
        self,
        file_content,
        file_name: str,
        user_id: str,
        before_file_path: str | None,
        temp_file_path: str | None,
    ):
        try:
            await self._ensure_profile_image_table()
            file_bytes = await self._read_file_bytes(file_content)
            file_path = save_profile_image(file_content=file_bytes, user_id=user_id, file_name=file_name)
            result = await self.db.execute(
                select(ProfileImage).where(ProfileImage.user_id == user_id)
            )
            existing_profile = result.scalars().first()
            if existing_profile:
                existing_profile.profile_file_path = str(file_path)
            else:
                new_profile_image = ProfileImage(
                    user_id=user_id,
                    profile_file_path=str(file_path)
                )
                self.db.add(new_profile_image)

            await self.db.commit()
            if existing_profile and before_file_path:
                delete_file(before_file_path)
            if temp_file_path:
                delete_temp_file(file_path=temp_file_path)
            return str(file_path)

        except Exception as e:
            await self.db.rollback()
            raise e

    async def get_profile_image_path(self, user_id: str)->str:
        await self._ensure_profile_image_table()
        stmt = select(ProfileImage.profile_file_path).where(ProfileImage.user_id == user_id)
        result = await self.db.execute(stmt)
        profile_path = result.scalars().first()
        if not profile_path:
            raise ProfileImageNotFound()
        return profile_path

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