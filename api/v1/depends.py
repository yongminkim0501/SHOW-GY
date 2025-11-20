from sqlalchemy.orm import Session
from fastapi import Depends, Request

from service.oauth.email_sender_service import MailSender
from service.redis.redis_dependency import redis_client
from service.oauth.mail_redis_repository import MailCRUD
from service.oauth.mail_service import MailService
from service.user.user_service import UserService
from service.user.user_repository import UserCRUD
from service.user.team_service import TeamService
from service.user.team_repository import TeamCRUD

#from database.mariadb_session import get_db
from database.local_develop_session import get_db

def get_user_crud(db: Session = Depends(get_db)):
    return UserCRUD(db)

def get_user_service(
        user_crud: UserCRUD = Depends(get_user_crud),
        token_service: TokenService = Depends(get_token_service)
)-> UserService:
    return UserService(crud=user_crud, token_service=token_service)

def get_redis():
    return redis_client

def get_mail_crud(redis: Depends(get_redis)):
    return MailCRUD(redis)

def get_mail_sender():
    return MailSender()

def get_mail_service(
        user_crud: UserCRUD = Depends(get_user_crud),
        mail_crud: MailCRUD = Depends(get_mail_crud),
        mail_sender: mailSender = Depends(get_mail_sender),
)-> MailService:
    return MailService(crud=mail_crud, user_crud = user_crud, sender=mail_sender)

def get_current_user(request: Request):
    return request.state.user

def get_team_crud(db: Session = Depends(get_db)):
    return TeamCRUD(db)

def get_team_service(
        team_crud: TeamCRUD = Depends(get_team_crud)
) -> TeamService:
    return TeamService(crud=team_crud)
