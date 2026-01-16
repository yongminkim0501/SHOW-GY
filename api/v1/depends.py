from redis import Redis
from sqlalchemy.orm import Session
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from models import User
from service.document.ban_repo import BanRepository
from service.document.ban_service import BanService
from service.jwt.token_redis_repository import JwtRepository
from service.oauth.email_sender_service import MailSender
from service.redis.redis_dependency import redis_client
from service.oauth.mail_redis_repository import MailCRUD
from service.oauth.mail_service import MailService
from service.jwt.token_service import JwtAuthService
from service.redis.redis_service import RedisClient
from service.user.user_service import UserService
from service.user.user_repository import UserCRUD
from service.team.team_service import TeamService
from service.team.team_repository import TeamCRUD

#from database.mariadb_session import get_db
from database.local_develop_session import get_db

def get_user_crud(db: Session = Depends(get_db))->UserCRUD:
    return UserCRUD(db)

def get_redis()->redis_client:
    return redis_client

def get_redis_client(redis_client:Redis = Depends(get_redis))->RedisClient:
    return RedisClient(redis_client=redis_client)

def get_jwt_repository(redis_client: Redis = Depends(get_redis_client))->JwtRepository:
    return JwtRepository(redis_client = redis_client)

def get_JwtAuthService(
        user_crud: UserCRUD = Depends(get_user_crud),
        jwt_redis: JwtRepository = Depends(get_jwt_repository)
)->JwtAuthService:
    return JwtAuthService(user_crud = user_crud, jwt_redis=jwt_redis)

def get_user_service(
        user_crud: UserCRUD = Depends(get_user_crud),
        token_repository: JwtRepository = Depends(get_jwt_repository)
)-> UserService:
    return UserService(crud=user_crud, token_repository=token_repository)

def get_mail_crud(redis:RedisClient = Depends(get_redis_client))->MailCRUD:
    return MailCRUD(redis)

def get_mail_sender()-> MailSender:
    return MailSender()

def get_not_login_mail_service(
        mail_crud: MailCRUD = Depends(get_mail_crud),
        mail_sender: MailSender = Depends(get_mail_sender),
) -> MailService:
    return MailService(mail_crud=mail_crud, sender=mail_sender)

def get_mail_service(
        user_crud: UserCRUD = Depends(get_user_crud),
        mail_crud: MailCRUD = Depends(get_mail_crud),
        mail_sender: MailSender = Depends(get_mail_sender),
)-> MailService:
    return MailService(mail_crud = mail_crud, user_crud = user_crud, sender=mail_sender)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

def get_current_user(
        token: str = Depends(oauth2_scheme),
        jwt_service: JwtAuthService = Depends(get_JwtAuthService)
)->User:
    return jwt_service.verify_token_and_get_user(token)

def get_team_crud(db: Session = Depends(get_db)) -> TeamCRUD:
    return TeamCRUD(db)

def get_team_service(
        team_crud: TeamCRUD = Depends(get_team_crud)
) -> TeamService:
    return TeamService(crud=team_crud)

def get_not_login_user_service(user_crud: UserCRUD = Depends(get_user_crud)) -> UserService:
    return UserService(crud=user_crud)

def get_ban_repo(db: Session = Depends(get_db))-> BanRepository:
    return BanRepository(db)

def get_ban_service(user_crud : UserCRUD = Depends(get_user_crud), ban_repo: BanRepository = Depends(get_ban_repo)) -> BanService:
    return BanService(user_crud = user_crud, ban_repo = ban_repo)