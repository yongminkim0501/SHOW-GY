from pydantic import BaseModel

class LLM_Response(BaseModel):
    status : str
    data : dict # 나중에 구체적인 형태로 변환 필요 dict? str?