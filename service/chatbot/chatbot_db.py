class ChatbotRepository:
    def __init__(self, db):
        self.db = db

    def save_ai_chat_db(self, session_id, data):
