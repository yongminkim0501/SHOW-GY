from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime

class UserBase(BaseModel):
    user_id: str = Field(..., max_length=20, description="이용자 가입 ID")
    user_pw: str = Field(..., max_length=72, description="이용자 가입 PW")
    last_name : str = Field(..., max_length = 8, description="이용자 실제 이름(성)")
    first_name : str = Field(..., max_length = 20, description="이용자 실제 이름")
    nickname : Optional[str] = Field(None, max_length=20, description="이용자 닉네임, default: 본인 실제 이름")
    email : str = Field(..., max_length = 50, description="ID찾기, 비번찾기, 가입 등에 사용 될 Email")

class UserCurrentResponse(BaseModel):
    user_id: str
    nickname: str
    email: str
    register_date: datetime

    model_config = ConfigDict(from_attributes=True)

class UserCreate(UserBase):
    pass

class UserUpdate(BaseModel):
    user_pw: Optional[str] = Field(None, max_length=72, description="변경할 비밀번호")
    last_name: Optional[str] = Field(None, max_length=8, description="변경할 성")
    first_name: Optional[str] = Field(None, max_length=20, description="변경할 이름")
    nickname: Optional[str] = Field(None, max_length=20, description="변경할 닉네임")
    email: Optional[str] = Field(None, max_length=50, description="변경할 이메일")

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

class EmailRequest(BaseModel):
    type : bool
    user_id : Optional[str] = Field(..., max_length=20, description="비밀 번호 확인을 위한 유저 ID")
    email : str = Field(..., max_length = 50, description="인증 이메일")

class EmailVerification(BaseModel):
    code : int
    email: str = Field(..., max_length=50, description="인증 이메일")

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenPayload(BaseModel):
    sub: str | None = None
    type: str | None = None
    exp: int | None = None