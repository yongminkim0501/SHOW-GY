from typing import Protocol

class AbstractLLMRepository(Protocol):
    def save_response(self, response: str)->None:
        Ellipsis(...)