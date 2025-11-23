from pydantic import BaseModel

from schema_base import BaseResponse

class TeamGenerate(BaseModel):
    team_name: str

class TeamParticipate(BaseModel):
    team_code: str

class TeamGenerateResponseData(BaseModel):
    team_name : str | None = None
    user_id : str | None = None
    team_owner : bool | True = True

class TeamParticipateResponseData(BaseModel):
    team_name : str | None = None
    user_id : str | None = None
    team_owner : bool | False = False

class TeamGenerateResponse(BaseResponse):
    message:str = "팀 생성에 성공했습니다."
    data : TeamGenerateResponseData | None = None

class TeamParticipateResponse(BaseResponse):
    message:str = "팀 참가에 성공했습니다."
    data : TeamParticipateResponseData | None = None