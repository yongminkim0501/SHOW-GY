from chatbot.core.interface import AbstractLLMRepository

class LLM_repository(AbstractLLMRepository):
    def __init__(self, db):
        self.db = db

    def save_response(self, response: str)->bool:
        return True