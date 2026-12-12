import aiosmtplib
from email.mime.multipart import MIMEMultipart

from core.config import settings
from core.exceptions import EmailSendError

class MailSender:
    def __init__(self):
        pass

    async def send_email(self, msg: MIMEMultipart, email: str) -> bool:
        try:
            # aiosmtplib를 이용한 비동기 전송
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_SERVER,
                port=settings.SMTP_PORT,
                username=settings.MANAGER_EMAIL,
                password=settings.MANAGER_PASSWORD,
                start_tls=True
            )
            return True

        except Exception as e:
            raise EmailSendError(detail=str(e))