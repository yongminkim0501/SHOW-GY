import pytest
from unittest.mock import MagicMock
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
def test_save_redis_data_success(redis_service, mock_redis_lib):
    # Given
    key, value, exp = "key", "value", 300
    
    # When
    redis_service.save_redis_data(key, value, exp)
    
    # Then
    mock_redis_lib.setex.assert_called_with(key, exp, value)

def test_save_redis_data_fail(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.setex.side_effect = Exception("Redis Error")
    
    # When & Then
    with pytest.raises(RedisStoreFail):
        redis_service.save_redis_data("key", "val", 100)

# 2. 데이터 조회 (Get)
def test_get_redis_data_success(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.get.return_value = b"stored_value"
    
    # When
    result = redis_service.get_redis_data("key")
    
    # Then
    assert result == b"stored_value"

def test_get_redis_data_fail(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.get.side_effect = Exception("Connection Error")
    
    # When & Then
    with pytest.raises(RedisFailGetData):
        redis_service.get_redis_data("key")

# 3. 데이터 삭제 (Delete)
def test_delete_redis_data_success(redis_service, mock_redis_lib):
    # When
    redis_service.delete_redis_data("key")
    
    # Then
    mock_redis_lib.delete.assert_called_with("key")

def test_check_redis_data(redis_service, mock_redis_lib):
    # Given
    mock_redis_lib.exists.return_value = 1 # 1 exists, 0 not exists
    
    # When
    result = redis_service.check_redis_data("token")
    
    # Then
    assert result is True