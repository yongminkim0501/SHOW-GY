from typing import Any

from pydantic import BaseModel

class ChatbotResponse(BaseModel):
    response: Any

class ChatbotRequest(BaseModel):
    query : str
    document : str

class ChatbotMainTopicSelectionResponse(BaseModel):
    query_id : int

class ChatbotMainTopicIDRequest(BaseModel):
    topic_id : int
    query : str | None = ""
    type : bool