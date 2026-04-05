from core.config import settings

class ChatbotService:
    def __init__(self, repo, document_service, redis_client):
        self.repo = repo
        self.document_service = document_service
        self.redis_client = redis_client

    async def request_llm_follow_up(
        self,
        session_id: str,
        document_id: str,
        user_id: str,
        request
    ):
        target_url = f"{settings.SERVER_URL}/api/v1/chatbot/request"
        if request.action == "first":
            document = request.delta_document
        thread_id = f"user:{user_id}|document:{document_id}|session:{session_id}"

        req = FirstCha


        return 0