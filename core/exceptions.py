class BaseCustomException(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message

class ChainRunningError(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=500, message=detail)

class RedisRuntimeError(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"에러 발생: {detail}")

class SearchEngineAmountError(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"에러 발생 : {detail}")

class InternalServerError(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"에러 발생: {detail}")

class SoupConnectionError(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"에러 발생: {detail}")