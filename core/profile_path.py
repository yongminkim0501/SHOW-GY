import uuid
from pathlib import Path

BASE_DIR = Path.cwd() / "images"

def save_profile_image(file_content, user_id: str, file_name: str):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    user_path = BASE_DIR / f"{user_id}"
    user_path.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file_name).name
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    final_path = user_path / unique_name
    with open(final_path, "wb") as buffer:
        buffer.write(file_content)
    return final_path

def save_temp_image(file_content, file_name:str):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    temp_path_dir = BASE_DIR / "temp"
    temp_path_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file_name).name
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    temp_path = temp_path_dir / unique_name
    with open(temp_path, 'wb') as buffer:
        buffer.write(file_content)
    return temp_path

def get_temp_profile_path(file_name : str):
    temp_path_dir = BASE_DIR / "temp"
    temp_path_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file_name).name
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    save_path = temp_path_dir / unique_name
    return save_path

def _validate_path_within_base(file_path: str | Path) -> Path:
    path_obj = Path(file_path).resolve()
    base_resolved = BASE_DIR.resolve()
    if not path_obj.is_relative_to(base_resolved):
        raise ValueError(f"허용되지 않은 경로입니다: {file_path}")
    return path_obj

def delete_temp_file(file_path: str | Path | None):
    if not file_path:
        return
    path_obj = _validate_path_within_base(file_path)
    if path_obj.exists():
        path_obj.unlink()
        print(f"임시 파일 삭제 완료: {path_obj}")

def delete_file(file_path: str | Path | None):
    if not file_path:
        return
    path_obj = _validate_path_within_base(file_path)
    if path_obj.exists():
        path_obj.unlink()
        print(f"파일 삭제 완료: {path_obj}")
    else:
        print("파일이 존재하지 않습니다.")