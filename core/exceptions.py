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

class GoogleAPIError(BaseCustomException):
    def __init__(self, status_code:int, detail: str):
        super().__init__(status_code=status_code, message=f"구글 API 에러 발생: {detail}")

class InternalServerErrorByGooglePart(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"구글 파트 내부 서버 에러: {detail}")

class JinaAPIError(BaseCustomException):
    def __init__(self, status_code: int, detail: str):
        super().__init__(status_code=status_code, message=f"Jina API 에러 발생: {detail}")

class NaverAPIError(BaseCustomException):
    def __init__(self, status_code:int, detail:str|None = None):
        super().__init__(status_code = status_code, message=f"네이버 API 에러 코드 발생")

class NaverAPINotItemError(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=400, message=f"네이버 호출 API에 item body가 업습니다.")

class InternalServerErrorByNaverPart(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"네이버 파트 내부 서버 에러: {detail}")

class InternalServerErrorByJinaPart(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"Jina 파트 내부 서버 에러: {detail}")

class JsonDecoderErrorCall(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=400, message=f"Json 디코딩 과정에서 에러가 발생하였습니다. 에러:{detail} 에러 발생 위치는 main_topic_tool.py")

class ActionError(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=400, message="Action 값이 올바르지 않습니다.")