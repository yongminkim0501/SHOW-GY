from pydantic import BaseModel

class TeamGenerate(BaseModel):
    team_name: str

class TeamParticipate(BaseModel):
    team_code: str

class TeamGenerateResponseData(BaseModel):
    team_name : str | None = None
    team_code : str | None = None
    user_id : str | None = None
    team_owner : bool = True

class TeamParticipateResponseData(BaseModel):
    team_name : str | None = None
    user_id : str | None = None
    team_owner : bool = False

class TeamGenerateResponse(BaseModel):
    status : str
    message : str = "팀 생성에 성공했습니다."
    data : TeamGenerateResponseData | None = None

class TeamParticipateResponse(BaseModel):
    status : str
    message : str = "팀 참가에 성공했습니다."
    data : TeamParticipateResponseData | None = None

class TeamResponseData(BaseModel):
    team_name : str
    team_id : str
    team_code : str
    team_owner : bool

class UserTeamResponse(BaseModel):
    status: str
    data : list[TeamResponseData]

class TeamUserQuitResponse(BaseModel):
    status: str
    message : str = "팀 탈퇴에 성공하였습니다."

class TeamMemberDataResponse(BaseModel):
    data : list[str]

class TeamMemberEditResponse(BaseModel):
    status: str
    team_data : TeamMemberDataResponse

class TeamEdit(BaseModel):
    team_code: str
    delete_member: list[str]
