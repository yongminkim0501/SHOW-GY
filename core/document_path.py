import shutil
import uuid
from pathlib import Path

from core.exceptions import DocumentPathError
from core.logger import logger

import os
BASE_DIR = Path(os.getenv("DOCUMENT_DIR", "")) if os.getenv("DOCUMENT_DIR") else Path.cwd() / "document"


def _validate_safe_name(name: str, field: str = "name") -> str:
    """경로 구분자, 부모 참조 차단."""
    if not name or name in (".", ".."):
        raise DocumentPathError(detail=f"허용되지 않은 {field}입니다.")
    if "/" in name or "\\" in name or "\x00" in name:
        raise DocumentPathError(detail=f"허용되지 않은 {field}입니다.")
    return name


def _validate_path_within_base(path: Path) -> Path:
    """경로가 BASE_DIR 내부에 있는지 검증 (path traversal 차단)."""
    base_resolved = BASE_DIR.resolve()
    # 존재하지 않는 경로도 검증하기 위해 parent를 거슬러 올라감
    candidate = path if path.is_absolute() else (BASE_DIR / path)
    try:
        # resolve(strict=False)로 존재 여부와 무관하게 정규화
        resolved = candidate.resolve()
        resolved.relative_to(base_resolved)
    except ValueError:
        raise DocumentPathError(detail="허용되지 않은 경로입니다.")
    return resolved

def get_pending_upload_path(team_id: str, original_filename: str) -> tuple[Path, str]:
    """
    팀 pending 디렉토리에 저장할 경로 생성. (절대 경로, DB 저장용 문자열)
    """
    _validate_safe_name(team_id, "team_id")
    safe_name = Path(original_filename).name
    pending_dir = _validate_path_within_base(BASE_DIR / "teams" / team_id / "pending")
    pending_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    save_path = pending_dir / unique_name
    return save_path, str(save_path)


def get_user_draft_upload_path(team_id: str, user_id: str, original_filename: str) -> tuple[Path, str]:
    """
    개인 drafts 디렉토리에 저장할 경로 생성.
    경로: document/teams/{team_id}/members/{user_id}/drafts/{uuid}_{original_filename}
    """
    _validate_safe_name(team_id, "team_id")
    _validate_safe_name(user_id, "user_id")
    safe_name = Path(original_filename).name
    draft_dir = _validate_path_within_base(
        BASE_DIR / "teams" / team_id / "members" / user_id / "drafts"
    )
    draft_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    save_path = draft_dir / unique_name
    return save_path, str(save_path)

def create_team_directory(team_id: str, team_leader_id: str):
    """
    pending : 승인 대기 문서 -> 팀장과 작성자 접근 가능 (팀장은 반려 및 승인 가능, 작성자는 승인 대기 취소 가능)
    published : 승인 문서 -> 팀원 전체 접근 가능 (팀원들은 보거나, 복사하여 새문서 _ver1 으로 편집만 가능)
    archive : 최종 보관 -> 관리자 접근 (전체 문서 삭제 가능, 보기 가능)
    """
    try:
        team_path = BASE_DIR / "teams" / team_id
        common_dirs = ["pending", "published", "archive","members"]
        for sub_dir in common_dirs:
            target_path = team_path / sub_dir
            target_path.mkdir(parents=True, exist_ok=True)
        create_user_directory(team_id = team_id, user_id = team_leader_id)
    except Exception:
        raise

def create_user_directory(team_id: str, user_id: str)->bool:
    """
    drafts : 작업 중인 문서
    trash : 휴지통
    """
    user_path = BASE_DIR / "teams" / team_id / "members" / user_id

    private_dirs = ["drafts","trash"]
    for sub_dir in private_dirs:
        target_path = user_path / sub_dir
        target_path.mkdir(parents=True, exist_ok=True)


def copy_file_to_user_drafts(source_path: str, team_id: str, user_id: str) -> tuple[Path, str]:
    """원본 파일을 사용자 drafts 디렉토리에 복사. (복사본 경로, DB 저장용 문자열) 반환."""
    _validate_safe_name(team_id, "team_id")
    _validate_safe_name(user_id, "user_id")
    src = _validate_path_within_base(Path(source_path))
    if not src.exists():
        raise DocumentPathError(detail=f"원본 파일이 존재하지 않습니다: {source_path}")

    draft_dir = _validate_path_within_base(
        BASE_DIR / "teams" / team_id / "members" / user_id / "drafts"
    )
    draft_dir.mkdir(parents=True, exist_ok=True)
    copy_name = f"{uuid.uuid4().hex}_{src.name}"
    dest = draft_dir / copy_name

    shutil.copy2(str(src), str(dest))
    return dest, str(dest)


def move_file_to_trash_by_name(team_id: str, user_id: str, file_name: str):
    """파일명만으로 pending 또는 published 폴더에서 파일을 찾아 휴지통으로 이동"""
    _validate_safe_name(team_id, "team_id")
    _validate_safe_name(user_id, "user_id")
    _validate_safe_name(file_name, "file_name")

    base_team_path = BASE_DIR / "teams" / team_id
    pending_path = _validate_path_within_base(base_team_path / "pending" / file_name)
    published_path = _validate_path_within_base(base_team_path / "published" / file_name)

    src_path = None
    if pending_path.exists():
        src_path = pending_path
    elif published_path.exists():
        src_path = published_path

    if src_path is None:
        raise DocumentPathError(detail=f"파일을 찾을 수 없습니다: {file_name}")

    trash_dir = _validate_path_within_base(base_team_path / "members" / user_id / "trash")
    trash_dir.mkdir(parents=True, exist_ok=True)
    # 동일 파일명 충돌 시 덮어쓰기로 인한 데이터 손실 방지
    dest_path = trash_dir / f"{uuid.uuid4().hex}_{file_name}"

    try:
        shutil.move(str(src_path), str(dest_path))
    except Exception as e:
        raise DocumentPathError(detail=f"파일 이동 중 오류 발생: {str(e)}")


def move_file_to_user_trash(source_path: str, team_id: str, user_id: str) -> str:
    """
    문서의 현재 위치에서 사용자 trash 폴더로 이동.
    반환값은 이동된 파일의 절대 경로 문자열.
    """
    _validate_safe_name(team_id, "team_id")
    _validate_safe_name(user_id, "user_id")
    src = _validate_path_within_base(Path(source_path))
    if not src.exists():
        raise DocumentPathError(detail=f"원본 파일이 존재하지 않습니다: {source_path}")

    trash_dir = _validate_path_within_base(
        BASE_DIR / "teams" / team_id / "members" / user_id / "trash"
    )
    trash_dir.mkdir(parents=True, exist_ok=True)
    # 같은 파일명을 두 번 휴지통으로 옮길 때 덮어쓰기로 인한 데이터 손실 방지
    dest = trash_dir / f"{uuid.uuid4().hex}_{src.name}"

    try:
        shutil.move(str(src), str(dest))
        return str(dest)
    except Exception as e:
        raise DocumentPathError(detail=f"파일 이동 중 오류 발생: {str(e)}")


def restore_file_from_user_trash(source_path: str, team_id: str, user_id: str) -> str:
    """
    휴지통 폴더의 파일을 사용자 drafts 폴더로 복원.
    반환값은 복원된 파일의 절대 경로 문자열.
    """
    _validate_safe_name(team_id, "team_id")
    _validate_safe_name(user_id, "user_id")
    src = _validate_path_within_base(Path(source_path))
    if not src.exists():
        raise DocumentPathError(detail=f"휴지통 파일이 존재하지 않습니다: {source_path}")

    drafts_dir = _validate_path_within_base(
        BASE_DIR / "teams" / team_id / "members" / user_id / "drafts"
    )
    drafts_dir.mkdir(parents=True, exist_ok=True)

    # trash 이동 시 붙은 uuid prefix(32자리 hex + "_") 제거하여 원래 이름 추정
    original_name = src.name
    if len(original_name) > 33 and original_name[32] == "_":
        try:
            int(original_name[:32], 16)
            original_name = original_name[33:]
        except ValueError:
            pass

    dest = drafts_dir / f"{uuid.uuid4().hex}_{original_name}"
    try:
        shutil.move(str(src), str(dest))
        return str(dest)
    except Exception as e:
        raise DocumentPathError(detail=f"파일 복원 중 오류 발생: {str(e)}")

def move_document(target_path:str, move_path:str)->bool:
    """
    document의 위치를 이동해야 할 경우 사용
    ex)
    """
    start_path = Path(target_path)
    end_path = Path(move_path)

    if start_path.exists():
        end_path.parent.mkdir(parents=True,exist_ok=True)

        shutil.move(str(start_path), str(end_path))
        logger.debug("파일 이동: %s -> %s", start_path, end_path)
        return True
    else:
        logger.warning("이동 대상 원본 파일 없음: %s", start_path)
        return False

def empty_directory(dir_path: str)->bool:
    """
    디렉토리 자체는 유지하고, 디렉토리 내부 하위 파일 삭제
    """
    try:
        path = Path(dir_path)

        for item in path.iterdir():
            if item.is_file():
                item.unlink()
            elif item.is_dir():
                shutil.rmtree(item)
        return True
    except Exception:
        return False

def delete_directory(dir_path: str)->bool:
    """
    디렉토리 삭제 및 하위 디렉토리, 파일 등 모두 삭제
    """
    try:
        path = Path(dir_path)
        if path.exists() and path.is_dir():
            shutil.rmtree(path)
        return True
    except Exception:
        return False

def delete_file(file_path:str):
    path = Path(file_path)
    try:
        if path.is_file():
            path.unlink()
            logger.debug("파일 삭제 완료: %s", file_path)
            return True
        else:
            logger.debug("삭제 대상 파일 없음: %s", file_path)
            return False
    except Exception as e:
        logger.warning("파일 삭제 실패 %s: %s", file_path, e)
        return False