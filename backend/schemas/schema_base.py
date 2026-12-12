from pydantic import BaseModel
from typing import Generic, TypeVar
from enum import Enum

T = TypeVar('T')

class ResponseStatus(str, Enum):
    SUCCESS = "success"
    FALSE = "false"
    ERROR = "error"

class BaseResponse(BaseModel):
    status: ResponseStatus
    message: str | None = None
    data: dict | None = None

class PaginationResponse(BaseModel, Generic[T]):
    status: str = "success"
    data: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int



