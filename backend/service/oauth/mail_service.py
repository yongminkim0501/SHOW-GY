from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from core.config import settings
from core.exceptions import EmailSendError, InvalidEmailCheck, NotMatchUserIdAndEmail
from schemas.email_schema import (
    EmailGenerateResponse,
    EmailRequest,
    EmailResponseData,
    EmailVerificationResponse,
    OnlyEmailMatchResponse,
)
from schemas.schema_base import ResponseStatus
from service.oauth.email_html_body import get_html_data

class MailService:
    def __init__(self, mail_crud, sender, user_crud=None):
        self.mail_repository = mail_crud
        self.user_crud = user_crud
        self.sender = sender

    async def match_email(self, email: str, code: int):
        check = await self.mail_repository.match_email(email=email, code=code)

        if check is False:
            raise InvalidEmailCheck()

        check_user = await self.user_crud.get_by_email(email=email)

        return EmailVerificationResponse(
            status=ResponseStatus.SUCCESS,
            data=EmailResponseData(
                user_id=check_user.user_id
            )
        )

    async def mail_generate(self, type: bool, email: str, user_id: str = ""):
        await self.type_email(type=type, email=email, user_id=user_id)
        await self.send_verfification(email=email)

        return EmailGenerateResponse(
            status=ResponseStatus.SUCCESS
        )

    async def type_email(self, type: bool, email: str, user_id: str = ""):
        # type=True  : 비밀번호 찾기 → user_id + email 매칭 검증 필수
        # type=False : 그 외 (회원가입 등) → 가입 안 된 이메일은 통과
        if type:
            return await self.__request_email_with_id(email=email, user_id=user_id)
        return await self.__request_email(email=email)

    async def __request_email(self, email: str):
        # 회원가입 단계: 유저가 없어도 True 반환
        user_by_email = await self.user_crud.get_by_email(email)
        return True

    async def __request_email_with_id(self, email: str, user_id: str):
        # 비밀번호 찾기 전용 — type_email(type=True) 흐름에서만 호출됨.
        # 회원가입은 __request_email 분기로 가니 여기서 가입 안 된 이메일은 명시적 에러로.
        from fastapi import HTTPException
        user_by_email = await self.user_crud.get_by_email(email)
        if not user_by_email:
            raise HTTPException(
                status_code=404,
                detail="가입되지 않은 이메일입니다.",
            )
        if user_by_email.user_id != user_id:
            raise NotMatchUserIdAndEmail()
        return True

    async def match_email(self, email: str, code: int):
        check = await self.mail_repository.match_email(email=email, code=code)
        if check is False:
            raise InvalidEmailCheck()
        check_user = await self.user_crud.get_by_email(email=email)
        user_id = check_user.user_id if check_user else None
        return EmailVerificationResponse(
            status=ResponseStatus.SUCCESS,
            data=EmailResponseData(user_id=user_id) if user_id else None
        )

    def __generate_msg(self, verify_num: int, email: str):
        msg = MIMEMultipart()
        msg['subject'] = '[SHOW-GY] 이메일 인증번호 안내'
        msg['From'] = settings.MANAGER_EMAIL
        msg["To"] = email

        html_body = get_html_data(verify_num=verify_num)
        msg.attach(MIMEText(html_body, 'html', 'utf-8'))
        return msg

    async def send_verfification(self, email: str):
        verify_nm = await self.mail_repository.send_verification_nm(email=email)
        msg = self.__generate_msg(verify_num=verify_nm, email=email)

        check = await self.sender.send_email(msg, email=email)
        if check is True:
            return check
        raise EmailSendError()

    async def not_login_match_email(self, email: str, code: int):
        check = await self.mail_repository.match_email(email=email, code=code)
        if check is False:
            raise InvalidEmailCheck()
        reset_token = await self.mail_repository.create_reset_token(email=email)
        return OnlyEmailMatchResponse(reset_token=reset_token)

    async def not_login_generation_email(self, email: str):
        await self.send_verfification(email=email)
        return EmailGenerateResponse(status=ResponseStatus.SUCCESS)