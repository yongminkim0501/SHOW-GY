from service.redis.redis_service import RedisClient

class DocumentService:
    def __init__(self, repo, redis:RedisClient):
        self.repo = repo
        self.redis = redis

    async def parse_to_json_list(self, document_html: str):
        soup_object = await self.repo.get_soup_object(html = document_html)
        block_list = await self.repo.formal_parse(element = soup_object)
        return block_list

    async def