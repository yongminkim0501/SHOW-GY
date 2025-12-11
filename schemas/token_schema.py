from pydantic import BaseModel

from schema_base import ResponseStatus

class TokenPayload(BaseModel):
    sub: str | None = None
    type: str | None = None
    exp: int | None = None

class RefreshAccessTokenResponseData(BaseModel):
    access_token : str

class RefreshAccessTokenResponse(BaseModel):
    status : str = ResponseStatus.SUCCESS
    message : str = "access 토큰을 재생성했습니다."
    data : RefreshAccessTokenResponseData
