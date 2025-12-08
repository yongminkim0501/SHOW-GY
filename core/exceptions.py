class BaseCustomException(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message

class ChainRunningError(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=500, message=f"체인 실행 중 오류 발생 : {detail}")

class RedisRuntimeError(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"에러 발생: {detail}")