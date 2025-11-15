from typing import Optional
from pydantic import BaseModel, Field
from datetime import datetime

class UserBase(BaseModel):
    user_id: str = Field(..., max_length=20, description="이용자 가입 ID")
    user_pw: str = Field(..., max_length=72, description="이용자 가입 PW")
    last_name : str = Field(..., max_length = 8, description="이용자 실제 이름(성)")
    first_name : str = Field(..., max_length = 20, description="이용자 실제 이름")
    nickname : Optional[str] = Field(None, max_length=20, description="이용자 닉네임, default: 본인 실제 이름")
    email : str = Field(..., max_length = 20, description="ID찾기, 비번찾기, 가입 등에 사용 될 Email")

class UserCreate(UserBase):
    pass

class UserResponse(BaseModel):
    user_id : str = Field(..., max_length=20, description="유저 ID")
    nickname : str = Field(None, max_length=20, description="유저 닉네임")
    register_date: datetime

    class Config:
        from_attributes = True

class UserLogin(BaseModel):
    user_id : str = Field(..., max_length=20, description="로그인 ID")
    user_pw : str = Field(..., max_length=72, description="로그인 pw")

class UserLoginResponse(BaseModel):
    user_id: str = Field(..., max_length=20, description="유저 ID")
    nickname: str = Field(None, max_length=20, description="유저 닉네임")
    register_date : datetime
    access_token : str
    refresh_token: str
    token_type : str

class UserLogout(BaseModel):
    token: str

class RefreshTokenRequest(BaseModel):
    refresh_token: str