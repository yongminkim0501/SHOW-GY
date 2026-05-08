import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

from api.v1.depends import verify_admin_token
from core.config import settings
from service.redis.redis_dependency import redis_client

router = APIRouter()

STREAM_KEY = "stream:api_calls"


def _decode(value):
    """Redis Stream 필드는 bytes 또는 str로 옴 — 문자열로 통일."""
    return value.decode("utf-8") if isinstance(value, (bytes, bytearray)) else value


@router.get("/recent-calls")
async def get_recent_calls(
    limit: int = Query(200, ge=1, le=1000),
    since_id: str = Query("0-0", description="Stream entry ID 이후만 (incremental polling)"),
    _: None = Depends(verify_admin_token),
):
    """API 호출 로그 최근 N건 (Redis Stream에서)."""
    try:
        # XREVRANGE: 최신 → 과거 순서
        raw = await redis_client.xrevrange(STREAM_KEY, "+", since_id, count=limit)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Redis 조회 실패: {e}")

    data = []
    for entry_id, fields in raw:
        item = {"id": _decode(entry_id)}
        for k, v in fields.items():
            item[_decode(k)] = _decode(v)
        data.append(item)

    return {"status": "success", "count": len(data), "data": data}


@router.get("/routing-snapshot")
async def get_routing_snapshot(_: None = Depends(verify_admin_token)):
    """show-gy-AI의 describe_model_routing 호출 결과 프록시."""
    ai_url = f"{settings.SERVER_URL}/api/v1/admin/routing-snapshot"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(ai_url)
            resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"AI 서버 라우팅 조회 실패: {e}")
