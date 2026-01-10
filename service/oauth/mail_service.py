from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from core.exceptions import InvalidEmailCheck, UserNotFoundByEmail, NotMatchUserIdAndEmail, EmailSendError
from schemas import *
from core.config import settings
from service.oauth.email_html_body import get_html_data

class MailService:
    def __init__(self, mail_crud, sender, user_crud=None):
        self.mail_repository = mail_crud
        self.user_crud = user_crud
        self.sender = sender

    def match_email(self, email: str, code: int):
        check = self.mail_repository.match_email(email = email, code = code)

        if check is False:
            raise InvalidEmailCheck()

        check_user = self.user_crud.get_by_email(email = email)

        return EmailVerificationResponse(
            status=ResponseStatus.SUCCESS, # status 필드 추가
            data = EmailResponseData(
                user_id = check_user.user_id
            )
        )
    def mail_generate(self, type: bool, email:str, user_id: str= ""):
        self.type_email(type=type, email=email, user_id=user_id)
        self.send_verfification(email=email)

        return EmailGenerateResponse(
            status=ResponseStatus.SUCCESS
        )

    def type_email(self, type:bool, email:str, user_id: str = ""):
        if type:
            return self.__request_email(email=email)
        return self.__request_email_with_id(email = email, user_id = user_id)

    def __request_email(self, email:str):
        user_by_email = self.user_crud.get_by_email(email)
        if not user_by_email:
            raise UserNotFoundByEmail(email=email)
        return True

    def __request_email_with_id(self, email: str, user_id: str):
        user_by_email = self.user_crud.get_by_email(email)
        if not user_by_email:
            raise UserNotFoundByEmail(email=email)

        if user_by_email.user_id != user_id:
            raise NotMatchUserIdAndEmail()
        return True

    def __generate_msg(self, verify_num: int, email: str):
        msg = MIMEMultipart()
        msg['subject'] = '[SHOW-GY] 이메일 인증번호 안내'
        msg['From'] = settings.MANAGER_EMAIL
        msg["To"] = email

        # 깔끔한 디자인의 HTML 템플릿 (CSS 인라인 적용)
        html_body = get_html_data(verify_num=verify_num)
        msg.attach(MIMEText(html_body, 'html', 'utf-8'))
        return msg

    def send_verfification(self, email: str):
        verify_nm = self.mail_repository.send_verification_nm(email = email)
        msg = self.__generate_msg(verify_num=verify_nm, email=email)
        check = self.sender.send_email(msg, email=email)
        if check is True:
            return check
        raise EmailSendError()

    def not_login_match_email(self, email:str, code:int):
        check = self.mail_repository.match_email(email=email, code=code)
        if check is False:
            raise InvalidEmailCheck()
        return OnlyEmailMatchResponse()

    def not_login_generation_email(self, email:str):
        self.send_verfification(email=email)
        # status 필드 추가
        return EmailGenerateResponse(status=ResponseStatus.SUCCESS)