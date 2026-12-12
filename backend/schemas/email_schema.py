from typing import Optional

from pydantic import BaseModel, Field

class EmailRequest(BaseModel):
    type: bool = Field(..., description="True인 경우, 비밀번호 찾기 로직 | False 인 경우 나머지 2개")
    user_id: Optional[str] = Field(..., max_length=20, description="비밀 번호 확인을 위한 유저 ID")
    email: str = Field(..., max_length=50, description="인증 이메일")

class OnlyEmailRequest(BaseModel):
    email: str = Field(..., max_length=50, description="인증 이메일")

class FirstVerificationEmailRequest(BaseModel):
    email: str = Field(..., max_length=50, description="인증 이메일")
    code: int

class EmailResponseData(BaseModel):
    user_id : str = Field(..., max_length=20, description="찾은 ID")

class EmailGenerateResponse(BaseModel):
    status: str # status 필드 추가
    message : str = "인증번호 전송되었습니다."

class EmailVerification(BaseModel):
    code : int
    email: str = Field(..., max_length=50, description="인증 이메일")

class EmailVerificationResponse(BaseModel):
    status : str
    message : str = "Email 인증에 성공하였습니다."
    data : EmailResponseData | None = None

class OnlyEmailMatchResponse(BaseModel):
    message : str = "Email 인증에 성공하였습니다."
    reset_token : str | None = None