from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class UserBase(BaseModel):
    user_id: str = Field(..., max_length=20, description="이용자 가입 ID")
    user_pw: str = Field(..., max_length=72, description="이용자 가입 PW")
    last_name : str = Field(..., max_length = 8, description="이용자 실제 이름(성)")
    first_name : str = Field(..., max_length = 20, description="이용자 실제 이름")
    nickname : Optional[str] = Field(None, max_length=20, description="이용자 닉네임, default: 본인 실제 이름")
    email : str = Field(..., max_length = 50, description="ID찾기, 비번찾기, 가입 등에 사용 될 Email")

class UserCreate(UserBase):
    pass

class UserUpdate(BaseModel):
    user_pw: Optional[str] = Field(None, max_length=72, description="변경할 비밀번호")
    last_name: Optional[str] = Field(None, max_length=8, description="변경할 성")
    first_name: Optional[str] = Field(None, max_length=20, description="변경할 이름")
    nickname: Optional[str] = Field(None, max_length=20, description="변경할 닉네임")
    email: Optional[str] = Field(None, max_length=50, description="변경할 이메일")

class UserResponseData(BaseModel):
    user_id : str = Field(..., max_length=20, description="유저 ID")
    nickname : str = Field(None, max_length=20, description="유저 닉네임")
    register_date: datetime

    class Config:
        from_attributes = True

# [수정됨] 기본값(= None) 추가하여 에러 해결
class UserUpdateResponseData(BaseModel):
    user_id : str
    user_pw: str | None = None
    last_name: str | None = None
    first_name: str | None = None
    nickname: str | None = None
    email: str | None = None

    class Config:
        from_attributes = True

class UserDeleteResponseData(BaseModel):
    user_id : str = Field(..., max_length=20, description="유저 ID")

class UserCreateResponse(BaseModel):
    status : str
    message : str = "유저 회원 가입 성공"
    data: UserResponseData | None = None

class UserUpdateResponse(BaseModel):
    status : str
    message : str = "유저 데이터 업데이트 성공"
    data: UserUpdateResponseData | None = None

class UserDeleteResponse(BaseModel):
    status : str
    message : str = "유저 삭제 성공"
    data: UserDeleteResponseData | None = None

class UserLogin(BaseModel):
    user_id : str = Field(..., max_length=20, description="로그인 ID")
    user_pw : str = Field(..., max_length=72, description="로그인 pw")

class UserLoginResponseData(BaseModel):
    user_id : str = Field(..., max_length=20, description="유저 ID")
    nickname : str = Field(None, max_length=20, description="유저 닉네임")
    last_name : str = Field(..., max_length = 8, description="이용자 실제 이름(성)")
    first_name : str = Field(..., max_length = 20, description="이용자 실제 이름")
    email : str = Field(..., max_length = 50, description="사용자 Email")
    register_date : datetime


class UserLoginResponse(BaseModel):
    status: str
    data: UserLoginResponseData | None = None

class UserMeResponse(BaseModel):
    status: str
    data: UserLoginResponseData | None = None

class UserLogoutResponse(BaseModel):
    status : str
    message : str = "유저 로그아웃 되었습니다."

class UserRePasswordRequest(BaseModel):
    user_id : str = Field(..., max_length=20, description = "재설정 할 유저 접근하기 위한 유저 id")
    user_pw : str = Field(..., max_length=72, description = "재설정 할 pw")
    reset_token : str = Field(..., description = "이메일 인증 후 발급받은 비밀번호 재설정 토큰")

class UserRePassword(BaseModel):
    status : str
    message: str = "비밀번호 재설정에 성공하였습니다."

class UserIDCheckResponse(BaseModel):
    message: str = "새로운 ID 입니다."

class IdVerificationRequest(BaseModel):
    user_id : str

class TempProfileImageResponse(BaseModel):
    status : str
    profile_path : str

class SaveProfileImageResponse(BaseModel):
    status: str
    profile_path : str

class GetProfileImageResponse(BaseModel):
    status: str
    profile_path: str