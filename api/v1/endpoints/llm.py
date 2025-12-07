from fastapi import APIRouter, Depends

from api.v1.depends import get_llm_service
from service.llm.llm_service import LLM_service

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm")
async def large_language_model_call(query: str, llm_service:LLM_service = Depends(get_llm_service)):
    return llm_service.call(query=query)