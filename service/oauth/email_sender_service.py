import smtplib

from core.config import settings

class MailSender:

    def __init__(self):
        self.connection = None

    def __connect_email(self):
        connect_result = smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT)
        connect_result.starttls()
        connect_result.login(
            user=settings.MANAGER_EMAIL,
            password=settings.MANAGER_PASSWORD
        )
        return connect_result

    def send_email(self, msg, email:str)-> bool:
        try:
            self.connection = self.__connect_email()
            self.connection.sendmail(
                from_addr=settings.MANAGER_EMAIL,
                to_addrs=email,
                msg=msg.as_string()
            )
            self.connection.quit()
            return True
        except Exception as e:
            return False
