from typing import List
from pydantic import BaseModel

class BanGenerateResponse(BaseModel):
    success : bool
    ban_list : List[str]
    ban_context : str
    msg : str = "밴 리스트 생성에 성공하였습니다."

class BanInsertionResponse(BaseModel):
    success : bool
    ban_word_list : List[str]

class CreateBanListRequest(BaseModel):
    ban_word_list: List[str]
    ban_context : str # context 예시 데이터 id

class PatchBanListRequest(BaseModel):
    ban_word_list : List[str]

class InsertionBanWordRequest(BaseModel):
    ban_word_list : List[str]
    ban_context : str

class BanContextUpdateResponse(BaseModel):
    success: bool
    update_ban_context : str

class BanWordUpdateResponse(BaseModel):
    success: bool
    update_ban_word : List[str]
