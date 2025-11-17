def type_email(type:bool, email:str, user_id: str = ""):
# 비밀번호 찾기 이메일인지 확인 여부 (비밀번호 찾기인 경우 ID가 필요)
    if type:
        return request_email(email = email)
    return request_email_with_id(email = email, user_id = user_id)

def request_email(email: str) -> bool:
    return True

def request_email_with_id(email:str, user_id:str)->bool:
    return True

def match_email()->bool:
    return True