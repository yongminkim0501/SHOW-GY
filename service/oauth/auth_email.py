import random
import smtplib

from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from fastapi import HTTPException

from service.redis.redis_service import get_redis_data
from service.user.user_service import UserCRUD
from service.redis.redis_service import save_redis_data
from core.config import settings

def mail_generate(db: UserCRUD, type:bool, email:str, user_id:str=""):
    try:
        if type_email(db=db, type=type, email=email, user_id = user_id):
            check_bool = send_verification_nm(email=email)
            if check_bool:
                return {
                    "success": True,
                    "message": "인증 번호가 전송되었습니다."
                }
            return {
                "success": False,
                "message": "인증 번호 전송에 실패했습니다."
            }
    except Exception as e:
        return {
            "success": False,
            "message": f"인증 번호 전송에 실패했습니다. {str(e)}"
        }

def type_email(db:UserCRUD, type:bool, email:str, user_id: str = ""):
    # 비밀번호 찾기 이메일인지 확인 여부 (비밀번호 찾기인 경우 ID가 필요)
    if type:
        return request_email(email = email, db = db)
    return request_email_with_id(email = email, user_id = user_id, db = db)

def request_email(email: str, db: UserCRUD):
    user_by_email = db.get_by_email(email)
    if not user_by_email:
        raise HTTPException(status_code=404, detail="해당 이메일로 가입된 사용자가 없습니다.")
    return True

def request_email_with_id(email:str, user_id:str, db: UserCRUD)->bool:
    user_by_email = db.get_by_email(email)
    if not user_by_email:
        raise HTTPException(status_code = 404, detail = "해당 이메일로 가입된 사용자가 없습니다.")

    if user_by_email.user_id != user_id:
        raise HTTPException(status_code = 400, detail = "이메일과 아이디가 일치하지 않습니다.")

    return True

def match_email(email:str, code: int):
    try:
        stored_data = get_redis_data(email)
        if int(stored_data) == code:
            return {
                "success": True,
                "detail":"일치합니다."
            }
        return {
            "success": False,
            "detail": "일치하지 않습니다."
        }
    except Exception as e:
        raise HTTPException(status_code=404, detail="만료되었습니다.")

def send_verification_nm(email: str):
    verify_nm = random.randint(1000,9999)
    save_redis_data(email, verify_nm, exp=300)
    msg = generate_msg(verify_num=verify_nm, email=email)
    try:
        connection = connect_email()
        connection.sendmail(
            from_addr = settings.MANAGER_EMAIL,
            to_addrs = email,
            msg = msg.as_string()
        )
        connection.quit()
        return True
    except Exception as e:
        return False

def connect_email():
    connect_result = smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT)
    connect_result.starttls()
    connect_result.login(
        user = settings.MANAGER_EMAIL,
        password = settings.MANAGER_PASSWORD
    )
    return connect_result


def generate_msg(verify_num: int, email: str):
    msg = MIMEMultipart()
    msg['subject'] = '[SHOW-GY] 이메일 인증번호'
    msg['From'] = settings.MANAGER_EMAIL
    msg["To"] = email
    body = f"""
안녕하세요, SHOW-GY입니다.

인증번호: {verify_num}

이 코드는 5분 동안 유효합니다.
    """
    msg.attach(MIMEText(body, 'plain', 'utf-8'))
    return msg

