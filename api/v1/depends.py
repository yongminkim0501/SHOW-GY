from redis import Redis
from sqlalchemy.ext.asyncio import AsyncSession  
from fastapi import Depends, Cookie, HTTPException, Header

from models import User
from service.chatbot.chatbot_db import ChatbotRepository
from service.chatbot.chatbot_service import ChatBotService
from service.document.repo.ban_repo import BanRepository
from service.document.ban_service import BanService
from service.document.repo.document_repo import DocumentRepository
from service.document.document_service import DocumentService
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

import os
if os.getenv("ENV", "local") == "production":
    from database.mariadb_session import get_db
else:
    from database.local_develop_session import get_db

# AsyncSession 타입 적용
async def get_user_crud(db: AsyncSession = Depends(get_db)) -> UserCRUD:
    return UserCRUD(db)

async def get_redis() -> redis_client:
    return redis_client

async def get_redis_client(redis_client: Redis = Depends(get_redis)) -> RedisClient:
    return RedisClient(redis_client=redis_client)

async def get_jwt_repository(redis_client: Redis = Depends(get_redis_client)) -> JwtRepository:
    return JwtRepository(redis_client=redis_client)

async def get_JwtAuthService(
        user_crud: UserCRUD = Depends(get_user_crud),
        jwt_redis: JwtRepository = Depends(get_jwt_repository)
) -> JwtAuthService:
    return JwtAuthService(user_crud=user_crud, jwt_redis=jwt_redis)

async def get_user_service(
        user_crud: UserCRUD = Depends(get_user_crud),
        token_repository: JwtRepository = Depends(get_jwt_repository)
) -> UserService:
    return UserService(crud=user_crud, token_repository=token_repository)

async def get_mail_crud(redis: RedisClient = Depends(get_redis_client)) -> MailCRUD:
    return MailCRUD(redis)

async def get_mail_sender() -> MailSender:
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
) -> MailService:
    return MailService(mail_crud=mail_crud, user_crud=user_crud, sender=mail_sender)

async def get_current_user(
        access_token: str | None = Cookie(None),
        jwt_service: JwtAuthService = Depends(get_JwtAuthService)
) -> User:
    if not access_token:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")

    return await jwt_service.verify_token_and_get_user(access_token)

async def get_team_crud(db: AsyncSession = Depends(get_db)) -> TeamCRUD:
    return TeamCRUD(db)

async def get_team_service(
        team_crud: TeamCRUD = Depends(get_team_crud)
) -> TeamService:
    return TeamService(crud=team_crud)

async def get_not_login_user_service(user_crud: UserCRUD = Depends(get_user_crud)) -> UserService:
    return UserService(crud=user_crud)

async def get_ban_repo(db: AsyncSession = Depends(get_db)) -> BanRepository:
    return BanRepository(db)

async def get_ban_service(ban_repo: BanRepository = Depends(get_ban_repo)) -> BanService:
    return BanService(ban_repo=ban_repo)

async def get_document_repo(db: AsyncSession = Depends(get_db)) -> DocumentRepository:
    return DocumentRepository(db=db)

async def get_document_service(repo: DocumentRepository = Depends(get_document_repo),
                               )->DocumentService:
    return DocumentService(repo=repo)

async def get_chatbot_repo(db: AsyncSession = Depends(get_db))->ChatbotRepository:
    return ChatbotRepository(db=db)

async def get_chatbot_service(repo:ChatbotRepository = Depends(get_chatbot_repo),
                              document_service: DocumentService = Depends(get_document_service),
                              redis_client: Redis = Depends(get_redis_client)
                              )->ChatBotService:
    return ChatBotService(repo = repo, document_service=document_service, redis_client = redis_client)

async def verify_admin_token(x_admin_token: str | None = Header(None)):
    """단순 토큰 비교 admin 인증. ADMIN_TOKEN env 미설정 시 503으로 admin API 비활성."""
    expected = os.getenv("ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="ADMIN_TOKEN 미설정 — admin API 비활성")
    if x_admin_token != expected:
        raise HTTPException(status_code=401, detail="유효하지 않은 admin token")
