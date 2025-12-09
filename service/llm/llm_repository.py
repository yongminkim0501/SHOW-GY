from core.interface import AbstractLLMRepository

class LLM_repository(AbstractLLMRepository):
    def __init__(self, db):
        self.db = db

    def save_response(self, response: str)->None:
        return True