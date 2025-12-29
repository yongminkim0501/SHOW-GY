from typing import Any

from pydantic import BaseModel

class ChatbotResponse(BaseModel):
    response: Any

class ChatbotRequest(BaseModel):
    query : str
    document : str
