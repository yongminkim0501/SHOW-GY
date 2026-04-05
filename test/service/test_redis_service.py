import pytest
from unittest.mock import AsyncMock, MagicMock
from service.redis.redis_service import RedisClient
from core.exceptions import RedisStoreFail, RedisFailGetData, RedisTokenDeleteFail

@pytest.fixture
def mock_redis_lib():
    """실제 redis 라이브러리(redis.Redis)를 모킹"""
    return MagicMock()

@pytest.fixture
def redis_service(mock_redis_lib):
    return RedisClient(redis_client=mock_redis_lib)

# 1. 데이터 저장 (Save)
async def test_save_redis_data_success(redis_service, mock_redis_lib):
    # Given
    key, value, exp = "key", "value", 300
    mock_redis_lib.setex = AsyncMock()

    # When
    await redis_service.save_redis_data(key, value, exp)

    # Then
    mock_redis_lib.setex.assert_called_with(key, exp, value)

async def test_save_redis_data_fail(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.setex = AsyncMock(side_effect=Exception("Redis Error"))

    # When & Then
    with pytest.raises(RedisStoreFail):
        await redis_service.save_redis_data("key", "val", 100)

# 2. 데이터 조회 (Get)
async def test_get_redis_data_success(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.get = AsyncMock(return_value=b"stored_value")

    # When
    result = await redis_service.get_redis_data("key")

    # Then
    assert result == b"stored_value"

async def test_get_redis_data_fail(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.get = AsyncMock(side_effect=Exception("Connection Error"))

    # When & Then
    with pytest.raises(RedisFailGetData):
        await redis_service.get_redis_data("key")

# 3. 데이터 삭제 (Delete)
async def test_delete_redis_data_success(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.delete = AsyncMock()

    # When
    await redis_service.delete_redis_data("key")

    # Then
    mock_redis_lib.delete.assert_called_with("key")

async def test_check_redis_data(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.exists = AsyncMock(return_value=1) # 1 exists, 0 not exists

    # When
    result = await redis_service.check_redis_data("token")

    # Then
    assert result is True
