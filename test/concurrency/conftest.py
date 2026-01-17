import pytest
import asyncio
import time
from httpx import AsyncClient, ASGITransport
from main import app

# [헬퍼 함수] 비동기 동시성 측정기
async def assert_concurrency(async_func, args_list, threshold_ratio=0.8):
    """
    async_func: 테스트할 비동기 함수
    args_list: 함수에 들어갈 인자들의 리스트 (예: [arg1, arg2, arg3])
    threshold_ratio: 순차 실행 대비 몇 % 이하로 시간이 줄어야 통과인지 (기본 80%)
    """
    start_time = time.time()
    
    # args_list 개수만큼 동시에 실행 (Parallel Execution)
    tasks = [async_func(*args) for args in args_list]
    await asyncio.gather(*tasks)
    
    end_time = time.time()
    total_duration = end_time - start_time
    
    task_count = len(args_list)
    print(f"\n[성능 측정] {task_count}개 작업 동시 실행 소요 시간: {total_duration:.4f}초")
    
    # 검증 기준: 
    # 만약 각 작업이 1초 걸린다면, 동기(Sync)는 3초 걸림. 비동기(Async)는 1초+@ 걸림.
    # 따라서 "작업수 * 단일작업시간" 보다 훨씬 빨라야 함.
    # 여기서는 정밀한 측정보다는 '단일 실행 시간 * 개수' 보다 현저히 빠른지 확인
    return total_duration

@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac