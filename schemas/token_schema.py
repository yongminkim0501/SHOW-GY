from pydantic import BaseModel

from schemas.schema_base import BaseResponse


class TokenPayload(BaseModel):
    sub: str | None = None
    type: str | None = None
    exp: int | None = None

class RefreshAccessTokenResponseData(BaseModel):
    access_token : str

class RefreshAccessTokenResponse(BaseResponse):
    message : str = "access 토큰을 재생성했습니다."
    data : RefreshAccessTokenResponseData
