from fastapi import APIRouter, Depends

from service.llm.langchain_service import LangChainService
from api.v1.depends import get_llm

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm")
async def large_language_model(llm:LangChainService = Depends(get_llm))