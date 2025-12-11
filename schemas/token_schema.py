from pydantic import BaseModel

class TokenPayload(BaseModel):
    sub: str | None = None
    type: str | None = None
    exp: int | None = None

class RefreshAccessTokenResponseData(BaseModel):
    access_token : str

class RefreshAccessTokenResponse(BaseModel):
    status : str
    message : str = "access 토큰을 재생성했습니다."
    data : RefreshAccessTokenResponseData
