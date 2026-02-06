# 예외 처리 점검 보고서

코드 변경 없이 예외 처리 패턴만 점검한 결과입니다.

---

## 1. 전역 핸들러·예외 체계

### 1.1 등록된 예외 핸들러
- **main.py**: `BaseCustomException`만 `global_exception_handler`에 등록됨.
- **미등록**: `HTTPException`, 일반 `Exception`은 FastAPI 기본 동작으로 처리됨.

### 1.2 응답 형식 불일치
- **BaseCustomException**: `global_exception_handler`로 `{ "error_code", "message", "path" }` JSON 반환.
- **HTTPException**: FastAPI 기본은 `{ "detail": ... }` 형태.
- **영향**: `service/jwt/token_redis_repository.py`에서 `HTTPException(401)`, `HTTPException(403)` 사용 → 인증/토큰 오류 시 클라이언트가 받는 JSON 형식이 커스텀 예외와 다름. (동작은 하며, API 응답 스펙 통일 여부만 검토 대상.)

---

## 2. raise 사용 오류

### 2.1 인자 없이 `raise`만 사용
- **위치**: `service/document/document_service.py` 19행  
  `if not check: raise`
- **문제**: 재발생할 예외가 없음. `raise`만 쓰면 현재 컨텍스트의 활성 예외가 없을 때 `RuntimeError: No active exception to re-raise` 발생.
- **상황**: `check`가 False인 것은 “작성자 아님” 같은 비즈니스 조건이므로, “권한 없음”용 커스텀 예외를 정의해 `raise SomeException()` 형태로 던지는 것이 맞음.

### 2.2 BanService에서 예외를 return
- **위치**: `service/document/ban_service.py` 26, 33, 43, 52행  
  `return NotMatchTeamLeader()`
- **문제**: 예외 인스턴스를 반환값으로 돌려줌. API는 200 + 응답 스키마를 기대하는데, 실제로는 예외 객체가 반환되어 직렬화/클라이언트 처리 문제 가능.
- **권장**: `raise NotMatchTeamLeader()`로 변경해 404 등 적절한 status로 처리되도록 하는 것이 일관됨.

---

## 3. `except Exception` 후 `raise`만 하는 패턴

다음 위치에서 `except Exception:` 후 `await self.db.rollback()` 등만 하고 `raise`로 그대로 다시 던짐.

- **service/document/document_service.py** 28~29행  
  `move_to_trash` 전체 try/except
- **service/team/team_service.py** 28~29, 41~43, 81~83행  
  `member_edit`, `quit_user`, `generate_team_code` 내부
- **service/document/ban_repo.py** 33~35, 47~49, 89~90, 107~109행  
  `create_banlist_word`, `create_banlist_context`, `update_ban_word`, `update_ban_context`
- **service/chatbot/chatbot_db.py** 21~22, 37~38, 54~55, 69~70행  
  `save_ai_chat_db`, `generate_chat_session`, `update_chat_session_for_title`, `check_session_exists`
- **service/document/document_repo.py** 49~50, 61~63행  
  `check_document_writer`, `update_document_status`
- **core/document_path.py** 19~21행  
  `create_team_directory`

**점검 요약**  
- **역할**: DB rollback 등 정리 후 상위로 예외 전파. 동작 자체는 타당함.  
- **한계**:  
  - 예외 타입을 구체적으로 처리하지 않아, DB 무결성 오류·연결 오류 등이 모두 동일하게 상위로만 전달됨.  
  - 로깅을 하지 않아, 운영 시 원인 파악이 어렵고, `document_repo.get_file_path_and_team_info`처럼 `print(e)`만 있는 곳과 스타일이 혼재함.  
- **권장**:  
  - `IntegrityError`, `SQLAlchemyError` 등 구체 예외를 잡아 `DatabaseIntegrityError` 등 도메인 예외로 변환하는 처리는 `team_repository`처럼 필요한 구간에 한정해 두고,  
  - 나머지는 최소한 `logger.exception(...)` 등으로 로깅 후 `raise`하는 정도만 정리해도 일관성·운영성이 좋아짐.

---

## 4. 예외 삼키기·False 반환

### 4.1 ban_repo – 실패 시 False 반환
- **위치**: `service/document/ban_repo.py` 33~36, 47~50행  
  `create_banlist_word`, `create_banlist_context`  
  `except Exception: rollback(); return False`
- **문제**: 호출자(BanService)는 True/False만 보므로, “이미 존재”, “제약 위반”, “연결 오류” 등을 구분할 수 없음. 클라이언트도 실패 사유를 알 수 없음.
- **권장**: 최소한 무결성 오류는 `DatabaseIntegrityError` 등으로 raise하고, 그 외는 로깅 후 raise 또는 실패 시 명시적 예외로 처리하는 편이 유지보수에 유리함.

### 4.2 document_path – 실패 시 False/반환만
- **위치**: `core/document_path.py`  
  - `move_published_to_trash` 61~64행: `except Exception as e: print(...); return False`  
  - `empty_directory` 96~97행: `except Exception: return False`  
  - `delete_directory` 108~109행: `except Exception: return False`  
  - `delete_file` 121~124행: `except Exception: print(...); return False`
- **문제**:  
  - 호출자(`document_service.move_to_trash` 등)는 반환값만 보고, 파일 시스템 오류 원인을 알 수 없음.  
  - `move_published_to_trash`가 False를 반환해도 `document_service`는 그대로 다음 단계(DB 업데이트 등)를 진행할 수 있어, “파일은 안 옮겨졌는데 DB만 휴지통 처리” 같은 불일치 가능.
- **권장**:  
  - 실패 시 예외를 던지거나,  
  - 반환값을 사용하는 쪽에서 False일 때 반드시 DB 업데이트를 하지 않도록 분기하고, 필요하면 예외로 전환하는 방식으로 정리하는 것이 안전함.

---

## 5. 예외 클래스 정의·메시지

### 5.1 EmailSendError – detail 미반영
- **위치**: `core/exceptions.py` 65~67행  
  `EmailSendError(detail: str | None = None)`  
  `message="이메일 전송에 실패했습니다."` (고정)
- **문제**: `email_sender_service`에서 `EmailSendError(detail=str(e))`로 넘겨도, 클라이언트/로그에는 `detail`이 포함되지 않음. 디버깅 시 유용한 정보가 빠짐.
- **참고**: 메시지에 상세 내용을 넣을 경우, 내부 오류 메시지를 그대로 노출하지 않도록 운영 환경에서는 마스킹하는 정책을 함께 고려하는 것이 좋음.

### 5.2 UserFailDelete – detail 미반영
- **위치**: `core/exceptions.py` 38~39행  
  `UserFailDelete(detail: str)`  
  `message="유저 삭제에 실패했습니다."` (고정)
- **문제**: `user_repository`에서 `UserFailDelete(detail="User not found")` 등으로 넘겨도 메시지에 반영되지 않음. 다른 Fail 계열은 `detail`을 message에 포함하는 경우가 있어 일관성이 떨어짐.

### 5.3 RedisTokenDeleteFail / RedisCodeIsDone 메시지 중복
- **위치**: `core/exceptions.py` 96~98, 100~102행  
  - `RedisTokenDeleteFail`: “인증번호가 만료되었거나 존재하지 않습니다.”  
  - `RedisCodeIsDone`: 동일 문구
- **문제**: 용도가 다름(토큰 삭제 실패 vs 인증번호 만료/없음)인데 클라이언트 메시지가 같아 구분이 어렵고, 오류 코드만으로 구분해야 함.

---

## 6. security.py – 예외 래핑

### 6.1 verify_access_token
- **위치**: `core/security.py` 35~43행  
  `except Exception as e: raise UnexpectedReason(e=str(e))`
- **동작**: JWT decode 실패(만료, 서명 오류, 형식 오류 등)를 모두 500 `UnexpectedReason`으로 변환.
- **점검**:  
  - 인증 실패는 보통 401로 구분하는 것이 REST 관례에 맞음.  
  - 현재는 모든 decode 오류가 500으로 나가므로, “만료/잘못된 토큰”과 “서버 내부 오류”를 클라이언트가 구분하기 어려움.  
  - 선택지: `jwt.ExpiredSignatureError` / `jwt.InvalidTokenError` 등은 401 + 적절한 메시지, 나머지만 500으로 래핑하는 방식 검토.

### 6.2 UserNotFound 인스턴스
- **위치**: `core/security.py` 40행  
  `raise UserNotFound` (괄호 없음)
- **동작**: Python에서 `raise UserNotFound`는 `UserNotFound()`와 동일하게 인스턴스를 만들어 던짐. 문법상 문제 없음.
- **일관성**: 다른 곳은 `raise UserNotFound()`처럼 호출 형태로 쓰는 경우가 많아, `raise UserNotFound()`로 통일하면 가독성에 도움됨.

---

## 7. JWT·토큰 관련

### 7.1 token_redis_repository – HTTPException 사용
- **위치**: `service/jwt/token_redis_repository.py` 19~23행  
  `check_current_user` 내부에서 `HTTPException(401)`, `HTTPException(403)` 사용.
- **점검**:  
  - FastAPI 기본 핸들러로 처리되므로 401/403은 정상 동작.  
  - 다만 프로젝트가 `BaseCustomException` + `global_exception_handler`로 응답 형식을 통일하고 있다면, 여기만 `HTTPException`을 쓰면 해당 구간만 `{ "detail": ... }` 형태가 됨.  
  - 필요 시 `AlreadyLogoutToken`, “유효하지 않은 토큰”용 커스텀 예외로 바꿔 형식 통일을 검토할 수 있음.

### 7.2 decode_jwt – 예외 삼키기
- **위치**: `service/jwt/token_redis_repository.py` 25~29행  
  `except Exception: return None`
- **동작**: decode 실패 시 None 반환. 호출부(`token_service.logout`)에서 `if not payload or "sub" not in payload`로 처리.
- **점검**:  
  - 로그아웃 시 잘못된 토큰이면 “유효하지 않은 토큰”으로 처리되는 흐름이라면 동작상 문제는 없음.  
  - 다만 “만료”와 “서명 오류” 등 원인을 로그로 남기지 않으면 운영 시 추적이 어렵고, 모든 Exception을 무조건 None으로만 처리하므로 필요 시 로깅 추가를 권장함.

---

## 8. extraction – 실패 시 DB 상태 변경 후 재raise

- **위치**: `service/document/extraction.py` 100~104행  
  `except Exception as e:`  
  `rollback(); doc.status = "failed"; commit(); raise InternalServerError(...)`
- **동작**:  
  - 실패 시 트랜잭션은 rollback한 뒤, 문서 상태만 "failed"로 바꾸고 그 변경을 commit한 다음, 클라이언트에는 500 + InternalServerError 메시지 반환.
- **점검**:  
  - “실패한 문서”를 DB에 기록하는 의도라면 타당한 패턴.  
  - 다만 `doc.status = "failed"` 설정이 같은 트랜잭션 밖에서 이루어지므로, rollback 후 별도 select/update로 "failed"를 넣는지, 현재 객체가 아직 유효한지(세션 만료 등) 한 번 더 확인해 두면 안전함.  
  - 예외 메시지에 `str(e)`를 넣는 부분은 내부 오류 노출 정책에 따라 운영 환경에서는 조정 여지가 있음.

---

## 9. document_repo – print만 하고 재raise

- **위치**: `service/document/document_repo.py` 32~34행  
  `get_file_path_and_team_info`  
  `except Exception as e: print(f"조회 중 오류 발생: {e}"); raise`
- **점검**:  
  - 로깅을 print에 의존하고 있어, 로그 수집·레벨 관리가 어렵고 다른 구간(예: team_repository)의 로거 사용과 스타일이 다름.  
  - 동작은 “원인 출력 후 전파”이므로 문제는 없고, 추후 `logger.exception(...)` 등으로 통일하는 것을 권장.

---

## 10. 긍정적 패턴 (참고)

- **team_repository**: `IntegrityError` → `TeamIntegrityError`, 그 외 → `InternalServerError`로 변환하고 `detail`에 메시지 포함. rollback 후 명시적 예외로 전파.
- **user_repository**: `DatabaseIntegrityError`, `UserFailUpdate`, `UserFailDelete`, `UserRePasswordFail` 등 도메인 예외로 변환 후 전파.
- **redis_service**: 모든 메서드에서 예외를 `RedisStoreFail`, `RedisFailGetData`, `RedisTokenDeleteFail` 등으로 래핑해 일관된 예외 체계 유지.
- **token_service.logout**: `HTTPException`은 그대로 재raise, 그 외는 로그 출력 후 `UserLogoutFail`로 래핑해 전파.

---

## 요약 표

| 구분 | 내용 |
|------|------|
| **즉시 수정 권장** | document_service의 `raise`만 사용(2.1), BanService의 `return NotMatchTeamLeader()`(2.2) |
| **응답 형식 통일 검토** | JWT/토큰 관련 HTTPException vs BaseCustomException(1.2, 7.1) |
| **예외 삼키기/False 반환** | ban_repo create 계열(4.1), document_path 전반(4.2) |
| **메시지·일관성** | EmailSendError/UserFailDelete의 detail 미반영(5.1, 5.2), Redis 예외 메시지 중복(5.3) |
| **로그·모니터링** | except 후 단순 raise 구간에 로깅 부재(3), decode_jwt(7.2), document_repo print(9) |
| **인증 예외 구분** | security.verify_access_token 401 vs 500(6.1) |

위 항목만 정리해도 예외 처리의 일관성과 운영 시 추적이 크게 나아집니다. 코드 수정은 하지 않았으며, 개선 시 위 순서대로 적용하는 것을 권장합니다.
