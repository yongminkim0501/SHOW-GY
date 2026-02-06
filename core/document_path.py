import shutil
import uuid
from pathlib import Path

from core.exceptions import DocumentPathError

BASE_DIR = Path("/show-gy-backend/document")


def get_pending_upload_path(team_id: str, original_filename: str) -> tuple[Path, str]:
    """
    팀 pending 디렉토리에 저장할 경로 생성. (절대 경로, DB 저장용 문자열)
    파일명은 고유하게 {uuid}_{original_filename} 형태로 생성.
    """
    pending_dir = BASE_DIR / "teams" / team_id / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{original_filename}"
    save_path = pending_dir / unique_name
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


def move_published_to_trash(team_id: str, user_id: str, file_name: str) -> bool:
    """
    팀 공용 문서함(/published)에서 특정 유저의 개인 휴지통(/trash)으로 이동.
    원본이 없으면 DocumentPathError 발생.
    """
    # BASE_DIR 기준: teams/{team_id}/published, teams/{team_id}/members/{user_id}/trash
    start_path = BASE_DIR / "teams" / team_id / "published" / file_name
    end_path = BASE_DIR / "teams" / team_id / "members" / user_id / "trash" / file_name

    if not start_path.exists():
        raise DocumentPathError(detail="원본 파일이 존재하지 않습니다")

    try:
        end_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(start_path), str(end_path))
        return True
    except Exception as e:
        raise DocumentPathError(detail=str(e))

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
        print(f"이동 : {start_path} -> {end_path}")
        return True
    else:
        print("원본 파일 x")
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
            print("파일 삭제 완료")
            return True
        else:
            print("파일이 존재하지 않습니다.")
            return False
    except Exception:
        print("오류가 발생하였습니다.")
        return False