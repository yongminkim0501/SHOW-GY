import pytest
from test.concurrency.conftest import assert_concurrency

@pytest.mark.asyncio
async def test_api_endpoints_concurrency(client):
    """실제 API 요청 50개를 동시에 보내서 처리 속도 확인"""
    
    async def call_api():
        # 존재하지 않는 경로라도 FastAPI가 처리하는 속도를 측정
        # (실제 DB 조회 API 경로로 변경 권장: 예 /api/v1/auth/checking_user_id)
        await client.get("/docs") 
    
    # 50개 동시 요청
    args = [() for _ in range(50)]
    
    # 50개가 순차적이라면 엄청 느리겠지만, 비동기라면 순식간임
    duration = await assert_concurrency(call_api, args)
    
    # 50개 요청이 2초 안에 끝나야 한다고 가정 (환경 따라 조정)
    assert duration < 2.0
    print(f"✅ API 50개 요청이 {duration:.4f}초 만에 처리되었습니다.")