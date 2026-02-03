#from database.mariadb_session import SessionLocal
from database.local_develop_session import SessionLocal
from .redis_dependency import redis_client
from ..document.document_repo import DocumentRepository
from ..document.document_service import DocumentService


class RedisWorker:
    def __init__(self):
        self.redis = redis_client

    async def run(self):
        await self.redis.config_set("notify-keyspace-events", "Ex")

        pubsub = self.redis.pubsub()
        await pubsub.psubscribe("__keyevent@0__:expired")

        try:
            async for message in pubsub.listen():
                if message["type"] == "pmessage":
                    await self.handle_event(message["data"])
        finally:
            await pubsub.close()

    async def handle_event(self, key: str):
        async with SessionLocal() as db:
            repo = DocumentRepository(db = db)
            DocumentService(repo = repo)