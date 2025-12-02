class BaseException(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message

class UserNotFound(BaseException):
    def __init__(self):
        super().__init__(status_code=404, message="해당 유저를 찾을 수 없습니다.")

class UserAlradyExistsByUserID(BaseException):
    def __init__(self, user_id: str):
        super().__init__(status_code=409, message= f"이미 존재하는 유저입니다: {user_id}")

class UserAlreadyExists(BaseException):
    def __init__(self, email:str):
        super().__init__(status_code=409, message=f"이미 등록된 이메일입니다: {email}")

class UserFailUpdate(BaseException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"업데이트에 실패하였습니다.")

class UserFailDelete(BaseException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message="유저 삭제에 실패했습니다.")

class UserRePasswordFail(BaseException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message="비밀번호 재설정에 실패했습니다.")

class TeamNotFound(BaseException):
    def __init__(self):
        super().__init__(status_code=404, message="해당 팀을 찾을 수 없습니다.")

class TeamIntegrityError(BaseException):
    def __init__(self, detail: str):
        super().__init__(status_code=409, message="무결성 제약 조건으로 인하여 팀 생성에 실패하였습니다.")

class TeamAlreadyHasLeader(BaseException):
    def __init__(self):
        super().__init__(status_code=409, message="이미 팀장이 존재합니다.")

class InvalidPassword(BaseException):
    def __init__(self):
        super().__init__(status_code=401, message="비밀번호가 일치하지 않습니다.")

class EmailSendError(BaseException):
    def __init__(self):
        super().__init__(status_code=500, message="이메일 전송에 실패했습니다.")

class RedisConnectionError(BaseException):
    def __init__(self):
        super().__init__(status_code=503, message="Redis 서버 연결에 실패했습니다.")

class DatabaseIntegrityError(BaseException):
    def __init__(self):
        super().__init__(status_code=409, message="데이터 무결성 제약 조건 위반이 발생했습니다.")

class InternalServerError(BaseException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"예상치 못한 서버 오류가 발생했습니다.")