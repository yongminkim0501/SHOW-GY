import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from service.team.team_service import TeamService
from core.exceptions import TeamNotFound
from models import Team, UserTeam

@pytest.fixture
def mock_team_crud():
    return MagicMock()

@pytest.fixture
def team_service(mock_team_crud):
    return TeamService(crud=mock_team_crud)

# 1. 팀 코드 생성 테스트
@patch("service.team.team_service.generate_code_user_id")
@patch("service.team.team_service.random_generate_code_user_id")
async def test_generate_team_code_success(mock_random_gen, mock_gen, team_service, mock_team_crud):
    # Given
    user_id = "user1"
    team_name = "MyTeam"
    mock_gen.return_value = "TEAM_CODE_1" # 첫 번째 생성 코드

    # Case: 생성된 코드가 중복되지 않음
    mock_team_crud.find_team_by_team_code = AsyncMock(return_value=None)
    mock_team_crud.register_team = AsyncMock()
    mock_team_crud.register_team_user = AsyncMock()

    # When
    result = await team_service.generate_team_code(team_name, user_id)

    # Then
    mock_team_crud.register_team.assert_called_with(team_code="TEAM_CODE_1", team_name=team_name)
    mock_team_crud.register_team_user.assert_called_with(team_code="TEAM_CODE_1", user_id=user_id, leader=True)
    assert result.data.team_owner is True
    assert result.data.team_name == team_name

@patch("service.team.team_service.generate_code_user_id")
@patch("service.team.team_service.random_generate_code_user_id")
async def test_generate_team_code_duplicate_retry(mock_random_gen, mock_gen, team_service, mock_team_crud):
    # Given
    mock_gen.return_value = "DUPLICATE_CODE"
    mock_random_gen.return_value = "NEW_CODE"

    # 첫 번째 호출(DUPLICATE_CODE)은 존재함, 두 번째 호출(NEW_CODE)은 존재 안 함(None)
    mock_team_crud.find_team_by_team_code = AsyncMock(side_effect=[True, None])
    mock_team_crud.register_team = AsyncMock()
    mock_team_crud.register_team_user = AsyncMock()

    # When
    await team_service.generate_team_code("MyTeam", "user1")

    # Then
    # register는 결국 NEW_CODE로 호출되어야 함
    mock_team_crud.register_team.assert_called_with(team_code="NEW_CODE", team_name="MyTeam")

# 2. 팀 참가 테스트
async def test_participate_team_success(team_service, mock_team_crud):
    # Given
    team_code = "VALID_CODE"
    user_id = "user2"
    mock_team = Team(team_id=team_code, team_name="ExistingTeam")
    mock_user_team = UserTeam(user_id=user_id, team_id=team_code, leader=False)

    mock_team_crud.find_team_by_team_code = AsyncMock(return_value=mock_team)
    mock_team_crud.register_team_user = AsyncMock(return_value=mock_user_team)

    # When
    response = await team_service.participate_team_by_team_code(team_code, user_id)

    # Then
    assert response.data.team_name == "ExistingTeam"
    assert response.data.team_owner is False
    mock_team_crud.register_team_user.assert_called_once()

async def test_participate_team_not_found(team_service, mock_team_crud):
    # Given: 팀 코드가 유효하지 않음
    mock_team_crud.find_team_by_team_code = AsyncMock(return_value=None)

    # When & Then
    with pytest.raises(TeamNotFound):
        await team_service.participate_team_by_team_code("INVALID", "user2")
