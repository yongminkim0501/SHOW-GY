import uuid
from pathlib import Path

BASE_DIR = Path("/show-gy-backend/images")

import shutil

def save_profile_image(file_content, user_id: str, file_name: str):
    user_path = BASE_DIR / f"{user_id}"
    user_path.mkdir(parents=True, exist_ok=True)
    user_dir = user_path
    unique_name = f"{uuid.uuid4().hex}_{file_name}"
    final_path = user_dir / unique_name
    with open(final_path, "wb") as buffer:
        buffer.write(file_content)
    return final_path

def save_temp_image(file_content, file_name:str):
    temp_path_dir = BASE_DIR / "temp"
    unique_name = f"{uuid.uuid4().hex}_{file_name}"
    temp_path = temp_path_dir / unique_name
    with open(temp_path, 'wb') as buffer:
        buffer.write(file_content)
    return temp_path

def get_temp_profile_path(file_name : str):
    temp_path_dir = BASE_DIR / "temp"
    temp_path_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{file_name}"
    save_path = temp_path_dir / unique_name
    return save_path

def delete_temp_file(file_name:str):
    file_path = get_temp_profile_path(file_name = file_name)
    if file_path.exists():
        file_path.unlink()
        print(f"임시 파일 삭제 완료: {file_path}")

def delete_file(file_path):
    if file_path.exists():
        file_path.unlink()
        print(f"파일 삭제 완료: {file_path}")
    else:
        print("파일이 존재하지 않습니다.")