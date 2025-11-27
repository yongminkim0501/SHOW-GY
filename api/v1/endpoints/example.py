from fastapi import APIRouter

router = APIRouter(tags = ["챗봇"])

@router.post("/api/v1/llm")
async def