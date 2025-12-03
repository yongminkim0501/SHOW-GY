from fastapi import APIRouter, Depends

from service.llm.llm_service import LLMService
from api.v1.depends import get_llm_service

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm")
async def large_language_model_call(query: str, llm_service:LLMService = Depends(get_llm_service)):
    return llm_service.llm_call(query=query)