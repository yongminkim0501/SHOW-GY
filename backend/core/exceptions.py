class BaseCustomException(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message

class UnexpectedReason(BaseCustomException):
    def __init__(self, e: str):
        super().__init__(status_code=500, message=f"예기치 못한 에러가 발생하였습니다. error: {e}")

class UserNotFound(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=404, message="해당 유저를 찾을 수 없습니다.")

class UserLogoutFail(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message = f"로그아웃에 실패 하였습니다. : {detail}")

class UserNotFoundByEmail(BaseCustomException):
    def __init__(self, email:str):
        super().__init__(status_code=404, message=f"해당 이메일로 가입된 유저를 찾을 수 없습니다. 이메일 : {email}")

class NotMatchUserIdAndEmail(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=400, message=f"유저의 아이디와 이메일이 일치하지 않습니다.")

class UserAlradyExistsByUserID(BaseCustomException):
    def __init__(self, user_id:str):
        super().__init__(status_code=409, message= f"이미 존재하는 유저입니다: {user_id}")

class UserAlreadyExists(BaseCustomException):
    def __init__(self, email:str):
        super().__init__(status_code=409, message=f"이미 등록된 이메일입니다: {email}")

class UserFailUpdate(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"업데이트에 실패하였습니다. {detail}")

class UserFailDelete(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"유저 삭제에 실패했습니다. {detail}")

class UserRePasswordFail(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=500, message="비밀번호 재설정에 실패했습니다.")

class TeamNotFound(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=404, message="해당 팀을 찾을 수 없습니다.")

class TeamIntegrityError(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=409, message="무결성 제약 조건으로 인하여 팀 생성에 실패하였습니다.")

class TeamAlreadyHasLeader(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=409, message="이미 팀장이 존재합니다.")

class AlreadyTeamMember(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=409, message="이미 해당 팀의 멤버입니다.")

class AlreadyPendingJoinRequest(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=409, message="이미 가입 신청이 대기중입니다.")

class JoinRequestNotFound(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=404, message="처리할 가입 신청을 찾을 수 없습니다.")

class NotTeamLeader(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=403, message="팀장만 수행할 수 있는 작업입니다.")

class InvalidPassword(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=401, message="비밀번호가 일치하지 않습니다.")

class EmailConnectionFail(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=503, message="이메일 서버 연결에 실패하였습니다.")

class EmailSendError(BaseCustomException):
    def __init__(self, detail: str | None = None):
        msg = "이메일 전송에 실패했습니다."
        if detail:
            msg = f"{msg} {detail}"
        super().__init__(status_code=500, message=msg)

class RedisFailGetData(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=500, message="Redis 데이터 가져오기에 실패하였습니다.")

class RedisConnectionError(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=503, message="Redis 서버 연결에 실패했습니다.")

class RedisStoreFail(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=500, message="Redis 저장에 실패하였습니다.")

class DatabaseIntegrityError(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=409, message="데이터 무결성 제약 조건 위반이 발생했습니다.")

class InternalServerError(BaseCustomException):
    def __init__(self, detail:str):
        super().__init__(status_code=500, message=f"예상치 못한 서버 오류가 발생했습니다.")

class InvalidEmailCheck(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=401, message="이메일 인증에 실패했습니다.")

class AlreadyLogoutToken(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=401, message="이미 로그아웃 한 토큰 입니다.")

class RedisTokenDeleteFail(BaseCustomException):
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"토큰 삭제에 실패했습니다. {detail}")

class RedisCodeIsDone(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=410, message="인증번호가 만료되었거나 존재하지 않습니다.")

class NotMatchTeamLeader(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=403, message="팀 리더 권한이 없습니다.")


class DocumentAccessDenied(BaseCustomException):
    """문서 작성자가 아니거나 휴지통 이동 권한이 없을 때"""
    def __init__(self):
        super().__init__(status_code=403, message="해당 문서에 대한 권한이 없습니다.")


class DocumentPathError(BaseCustomException):
    """파일/경로 작업 실패 시"""
    def __init__(self, detail: str):
        super().__init__(status_code=500, message=f"문서 경로 처리 중 오류가 발생했습니다. {detail}")


class InvalidDocumentStatus(BaseCustomException):
    """문서 status 값이 허용되지 않을 때 (예: release 시 pending/approved 외)"""
    def __init__(self, detail: str = "허용되지 않은 문서 상태입니다."):
        super().__init__(status_code=400, message=detail)


class ProfileImageNotFound(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=404, message="프로필 이미지를 찾을 수 없습니다.")