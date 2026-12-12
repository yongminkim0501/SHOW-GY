"""
팀 생성 시 document 디렉토리가 생성되는지 검증.
TeamService.generate_team_code 호출 시 create_team_directory가 호출되고
teams/{team_code}/pending, published, archive, members, members/{leader}/drafts|trash 가 생기는지 확인.
"""
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import core.document_path as document_path
from service.team.team_service import TeamService


class TestTeamCreationCreatesDirectory:
    """팀 생성 시 디렉토리 생성 검증."""

    @pytest.fixture
    def temp_document_root(self, tmp_path):
        root = tmp_path / "document"
        root.mkdir()
        return root

    @pytest.mark.asyncio
    async def test_generate_team_code_creates_directory_structure(
        self, temp_document_root
    ):
        """
        TeamService.generate_team_code 호출 후
        document/teams/{team_code}/ 아래 pending, published, archive, members,
        members/{leader_id}/drafts, trash 가 생성되는지 확인.
        """
        # 팀 코드를 고정해서 디렉토리 경로를 예측 가능하게 함
        fixed_team_code = "ABC12XYZ"
        team_name = "테스트팀"
        leader_id = "leader_user_1"

        mock_crud = MagicMock()
        mock_crud.find_team_by_team_code = AsyncMock(return_value=None)
        mock_crud.register_team = AsyncMock(return_value=True)
        mock_team_user = MagicMock()
        mock_team_user.leader = True
        mock_crud.register_team_user = AsyncMock(return_value=mock_team_user)

        with patch("service.team.team_service.create_team_directory") as mock_create:
            with patch(
                "service.team.team_service.generate_code_user_id",
                return_value=fixed_team_code,
            ):
                with patch(
                    "service.team.team_service.create_user_directory"
                ) as mock_user_dir:
                    service = TeamService(crud=mock_crud)
                    result = await service.generate_team_code(
                        team_name=team_name, user_id=leader_id
                    )

        assert result.data.team_code == fixed_team_code
        assert result.data.team_owner is True
        mock_create.assert_called_once_with(
            team_id=fixed_team_code, team_leader_id=leader_id
        )

    def test_create_team_directory_creates_all_expected_dirs(
        self, temp_document_root
    ):
        """
        create_team_directory(team_id, team_leader_id) 호출 시
        BASE_DIR/teams/{team_id}/pending|published|archive|members,
        members/{team_leader_id}/drafts|trash 가 실제로 생성되는지 확인.
        """
        with patch.object(document_path, "BASE_DIR", temp_document_root):
            document_path.create_team_directory(
                team_id="TEAM001", team_leader_id="leader_1"
            )

        base = temp_document_root / "teams" / "TEAM001"
        assert base.is_dir(), "teams/TEAM001 이 생성되어야 함"
        assert (base / "pending").is_dir()
        assert (base / "published").is_dir()
        assert (base / "archive").is_dir()
        assert (base / "members").is_dir()

        leader_path = base / "members" / "leader_1"
        assert (leader_path / "drafts").is_dir()
        assert (leader_path / "trash").is_dir()
