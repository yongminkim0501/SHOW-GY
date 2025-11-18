import re
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password:str)->str:
    return pwd_context.hash(password)

def verify_password(password: str, hashed_password: str)->bool:
    return pwd_context.verify(password, hashed_password)

def generate_code_user_id(user_id : str):
    generated_team_code = hash_password(user_id)
    clean_code = re.sub(r'[^A-Za-z0-9]', '', generated_team_code)
    team_code = clean_code[:8].upper()
    return team_code