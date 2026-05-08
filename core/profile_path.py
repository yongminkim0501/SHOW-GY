import uuid
from pathlib import Path

import os
BASE_DIR = Path(os.getenv("IMAGE_DIR", "")) if os.getenv("IMAGE_DIR") else Path.cwd() / "images"
_BASE_DIR_RESOLVED = BASE_DIR.resolve()


def _make_unique_name(file_name: str) -> str:
    safe_name = Path(file_name).name
    return f"{uuid.uuid4().hex}_{safe_name}"


def _validate_path_within_base(file_path: str | Path) -> Path:
    path_obj = Path(file_path).resolve()
    if not path_obj.is_relative_to(_BASE_DIR_RESOLVED):
        raise ValueError("허용되지 않은 경로입니다.")
    return path_obj


def save_profile_image(file_content, user_id: str, file_name: str):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    user_path = BASE_DIR / f"{user_id}"
    user_path.mkdir(parents=True, exist_ok=True)
    final_path = user_path / _make_unique_name(file_name)
    with open(final_path, "wb") as buffer:
        buffer.write(file_content)
    return final_path

def save_temp_image(file_content, file_name:str):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    temp_path_dir = BASE_DIR / "temp"
    temp_path_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_path_dir / _make_unique_name(file_name)
    with open(temp_path, 'wb') as buffer:
        buffer.write(file_content)
    return temp_path

def get_temp_profile_path(file_name : str):
    temp_path_dir = BASE_DIR / "temp"
    temp_path_dir.mkdir(parents=True, exist_ok=True)
    save_path = temp_path_dir / _make_unique_name(file_name)
    return save_path

def delete_file(file_path: str | Path | None):
    if not file_path:
        return
    path_obj = _validate_path_within_base(file_path)
    if path_obj.exists():
        path_obj.unlink()

def delete_temp_file(file_path: str | Path | None):
    delete_file(file_path)
