"""
문서 디렉토리 구조 검증: 저장 경로(pending), 팀/유저 디렉토리 생성, 휴지통 이동.
실제 document 폴더 대신 임시 디렉토리를 사용해 안전하게 실행한다.
"""
import pytest
from pathlib import Path

from core.exceptions import DocumentPathError


class TestGetPendingUploadPath:
    """get_pending_upload_path: 문서 저장 시 pending 경로 생성."""

    def test_pending_dir_created_under_teams(self, document_path_with_temp, temp_document_root):
        dp = document_path_with_temp
        team_id = "team_001"
        filename = "report.pdf"

        save_path, path_for_db = dp.get_pending_upload_path(
            team_id=team_id, original_filename=filename
        )

        assert save_path.is_absolute()
        assert path_for_db == str(save_path)
        assert temp_document_root / "teams" / team_id / "pending" == save_path.parent
        assert save_path.parent.exists()
        assert save_path.name.endswith("_report.pdf")
        assert save_path.name.startswith("_") is False  # uuid_ 로 시작

    def test_pending_path_is_unique_per_call(self, document_path_with_temp, temp_document_root):
        dp = document_path_with_temp
        team_id = "team_001"
        filename = "same.pdf"

        path1, _ = dp.get_pending_upload_path(team_id=team_id, original_filename=filename)
        path2, _ = dp.get_pending_upload_path(team_id=team_id, original_filename=filename)

        assert path1 != path2
        assert path1.parent == path2.parent == temp_document_root / "teams" / team_id / "pending"

    def test_can_write_file_at_returned_path(self, document_path_with_temp, temp_document_root):
        dp = document_path_with_temp
        team_id = "team_abc"
        filename = "test.pdf"
        content = b"PDF content here"

        save_path, path_for_db = dp.get_pending_upload_path(
            team_id=team_id, original_filename=filename
        )
        save_path.write_bytes(content)

        assert save_path.read_bytes() == content
        assert Path(path_for_db).read_bytes() == content


class TestGetUserDraftUploadPath:
    """get_user_draft_upload_path: 개인 drafts 디렉토리에 저장할 경로 생성."""

    def test_draft_dir_created_under_members(self, document_path_with_temp, temp_document_root):
        dp = document_path_with_temp
        team_id = "team_001"
        user_id = "user_001"
        filename = "report.pdf"

        save_path, path_for_db = dp.get_user_draft_upload_path(
            team_id=team_id, user_id=user_id, original_filename=filename
        )

        assert save_path.is_absolute()
        assert path_for_db == str(save_path)
        expected_parent = temp_document_root / "teams" / team_id / "members" / user_id / "drafts"
        assert expected_parent == save_path.parent
        assert save_path.parent.exists()
        assert save_path.name.endswith("_report.pdf")
        assert save_path.name.startswith("_") is False  # uuid_ 로 시작


class TestCreateTeamDirectory:
    """create_team_directory: 팀 디렉토리 구조 생성 (pending, published, archive, members)."""

    def test_creates_team_subdirs(self, document_path_with_temp, temp_document_root):
        dp = document_path_with_temp
        team_id = "team_xyz"
        leader_id = "user_leader"

        dp.create_team_directory(team_id=team_id, team_leader_id=leader_id)

        base = temp_document_root / "teams" / team_id
        assert (base / "pending").is_dir()
        assert (base / "published").is_dir()
        assert (base / "archive").is_dir()
        assert (base / "members").is_dir()
        assert (base / "members" / leader_id / "drafts").is_dir()
        assert (base / "members" / leader_id / "trash").is_dir()


class TestCreateUserDirectory:
    """create_user_directory: 멤버별 drafts, trash 생성."""

    def test_creates_user_drafts_and_trash(self, document_path_with_temp, temp_document_root):
        dp = document_path_with_temp
        team_id = "team_1"
        user_id = "user_1"

        dp.create_user_directory(team_id=team_id, user_id=user_id)

        user_path = temp_document_root / "teams" / team_id / "members" / user_id
        assert (user_path / "drafts").is_dir()
        assert (user_path / "trash").is_dir()


class TestMoveFileToTrashByName:
    """move_file_to_trash_by_name: pending 또는 published → members/{user_id}/trash 이동."""

    def test_moves_file_from_published_to_user_trash(
        self, document_path_with_temp, temp_document_root
    ):
        dp = document_path_with_temp
        team_id = "team_t1"
        user_id = "user_u1"
        file_name = "doc.pdf"

        published_dir = temp_document_root / "teams" / team_id / "published"
        published_dir.mkdir(parents=True, exist_ok=True)
        trash_dir = temp_document_root / "teams" / team_id / "members" / user_id / "trash"
        trash_dir.mkdir(parents=True, exist_ok=True)

        source_file = published_dir / file_name
        source_file.write_bytes(b"file content")

        dp.move_file_to_trash_by_name(
            team_id=team_id, user_id=user_id, file_name=file_name
        )

        assert source_file.exists() is False
        dest_file = trash_dir / file_name
        assert dest_file.exists()
        assert dest_file.read_bytes() == b"file content"

    def test_raises_when_source_does_not_exist(self, document_path_with_temp, temp_document_root):
        dp = document_path_with_temp
        team_id = "team_t1"
        user_id = "user_u1"
        file_name = "nonexistent.pdf"

        with pytest.raises(DocumentPathError) as exc_info:
            dp.move_file_to_trash_by_name(
                team_id=team_id, user_id=user_id, file_name=file_name
            )

        assert "파일을 찾을 수 없습니다" in str(exc_info.value.message)
