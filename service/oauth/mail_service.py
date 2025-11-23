from fastapi import HTTPException
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from schemas import EmailVerificationResponse, ResponseStatus, EmailGenerateResponse, EmailResponseData
from core.config import settings

class MailService:
    def __init__(self, mail_crud, user_crud, sender):
        self.mail_repository = mail_crud
        self.user_crud = user_crud
        self.sender = sender

    def match_email(self, email: str, code: int):
        check = self.mail_repository.match_email(email = email, code = code)
        # 이메일 인증 이후 반환 데이터가 어떤 과정이냐에 따라 다름, 이 부분에 대한 코드 분리 필요
        check_user = self.user_crud.get_by_email(email = email)
        if check:
            return EmailVerificationResponse(
                status = ResponseStatus.SUCCESS,
                data = EmailResponseData(
                    user_id = check_user.user_id
                )
            )
        return EmailVerificationResponse(
            status = ResponseStatus.FALSE,
            message = "이메일 인증에 실패했습니다."
        )
    def mail_generate(self, type: bool, email:str, user_id: str= ""):
        try:
            if self.type_email(type=type, email=email, user_id=user_id):
                check_bool = self.mail_repository.send_verification_nm(email=email)
                if check_bool:
                    return EmailGenerateResponse(
                        status = ResponseStatus.SUCCESS
                    )
                return EmailGenerateResponse(
                    status = ResponseStatus.FALSE,
                    message = "인증번호 전송에 실패했습니다."
                )
        except Exception as e:
            return {
                "success": False,
                "message": f"인증 번호 전송에 실패했습니다. {str(e)}"
            }

    def type_email(self, type:bool, email:str, user_id: str = ""):
        if type:
            return self.__request_email(email=email)
        return self.__request_email_with_id(email = email, user_id = user_id)

    def __request_email(self, email:str):
        user_by_email = self.user_crud.get_by_email(email)
        if not user_by_email:
            raise HTTPException(status_code=404, detail="해당 이메일로 가입된 사용자가 없습니다.")
        return True

    def __request_email_with_id(self, email: str, user_id: str):
        user_by_email = self.user_crud.get_by_email(email)
        if not user_by_email:
            raise HTTPException(status_code=404, detail="해당 이메일로 가입된 사용자가 없습니다.")

        if user_by_email.user_id != user_id:
            raise HTTPException(status_code=400, detail="이메일과 아이디가 일치하지 않습니다.")
        return True

    def __generate_msg(verify_num: int, email: str):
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

    def send_verfification(self, email: str):
        verify_nm = self.mail_repository.send_verification_nm(email = email)
        msg = self.mail_repository.generate_msg(verify_num=verify_nm, email=email)
        check = self.sender.send_email(msg, email=email)
        return check