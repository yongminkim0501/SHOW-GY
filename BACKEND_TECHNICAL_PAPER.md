# show-gy-backend 기술백서

> 모든 엔드포인트의 호출 순서, 분기 지점, 트랜잭션 경계, 외부 호출, 예외 처리, 그리고 백엔드에서 사용되는 LLM 프롬프트 전문을 정리한 단일 참조 문서.
>
> 기준 커밋: `temp/05_24` (2026-05-24)

---

## 목차
1. [개요](#1-개요)
2. [전역 인프라 / 부팅 시퀀스](#2-전역-인프라--부팅-시퀀스)
3. [미들웨어 체인](#3-미들웨어-체인)
4. [예외 정규화 핸들러](#4-예외-정규화-핸들러)
5. [인증 토대 (JWT · 쿠키 · 비밀번호)](#5-인증-토대-jwt--쿠키--비밀번호)
6. [DI 컨테이너](#6-di-컨테이너)
7. [엔드포인트 카탈로그](#7-엔드포인트-카탈로그)
   - 7.1 운영/관리자 — `/metrics`, `/api/v1/admin/*`
   - 7.2 인증 — `/api/v1/auth/*`
   - 7.3 사용자 — `/api/v1/user/*`
   - 7.4 금칙어 — `/api/v1/ban/*`
   - 7.5 문서 — `/api/v1/document/*`
   - 7.6 챗봇 프록시 — `/api/v1/chatbot/*`
8. [백그라운드 파이프라인](#8-백그라운드-파이프라인)
   - 8.1 단일 업로드 후 추출 — `run_extraction_pipeline`
   - 8.2 멀티 업로드 요약 — `run_summarize_pipeline`
9. [LLM 프롬프트 전문](#9-llm-프롬프트-전문)
   - 9.1 Gemini doc_type별 추출 프롬프트 (5종)
   - 9.2 Claude reduce SYSTEM_PROMPT
   - 9.3 챗봇 "팀장 스타일" 트리거 패턴
10. [도메인 데이터 모델](#10-도메인-데이터-모델)
11. [운영 가시성](#11-운영-가시성)

---

## 1. 개요

`show-gy-backend`는 **FastAPI(async) + SQLAlchemy 2 + Redis** 위에 구축된 문서 협업 플랫폼의 API 게이트웨이입니다. 다음 역할을 합니다.

- 인증/권한 검증 (JWT HS256, HttpOnly Cookie)
- 사용자/팀/문서/금칙어 CRUD
- AI 서비스(`show-gy-AI`) 프록시 (사설망 가정, JWT 미부착)
- 백그라운드 추출 파이프라인 (PDF → 텍스트/메타/벡터/프로파일)
- 멀티 파일 요약 파이프라인 (Gemini map + Claude reduce)
- 운영 가시성 (Prometheus + Redis Stream)

### 의존하는 외부 자원
| 자원 | 용도 | 라이브러리 |
|---|---|---|
| MariaDB / SQLite | 운영/로컬 DB | aiomysql / aiosqlite |
| Redis | JWT 블랙리스트, 챗봇 세션, 메일 코드, API 호출 로그 Stream | redis[hiredis] |
| Gmail SMTP | 이메일 인증/비밀번호 재설정 코드 발송 | aiosmtplib |
| show-gy-AI (HTTP) | 챗봇/평가/Profile 빌드 | httpx |
| LlamaCloud (API) | PDF 본문 markdown 추출 (선택) | llama-parse |
| Anthropic API | Claude reduce 요약 | anthropic |
| Google Gemini API | doc_type별 map 추출 | google-generativeai |
| Prometheus | 메트릭 수집 | prometheus-client |

---

## 2. 전역 인프라 / 부팅 시퀀스

`main.py` 부팅 순서:
```
FastAPI 인스턴스 생성
  ├─ add_exception_handler(BaseCustomException)        # 도메인 예외
  ├─ add_exception_handler(StarletteHTTPException)     # FastAPI/HTTP 예외
  ├─ add_exception_handler(Exception)                  # 미캐치 예외
  ├─ add_middleware(CORSMiddleware)                    # settings.CORS_ORIGINS
  ├─ add_middleware(PrometheusMiddleware)              # HTTP/사용자/리소스 메트릭
  ├─ add_middleware(CallLogMiddleware)                 # Redis Stream에 1건 push
  ├─ include_router(router_v1, prefix="/api/v1")
  └─ @app.get("/metrics")  IP whitelist (METRICS_ALLOWED_IPS)
```

미들웨어 등록 순서가 **역순으로 실행**되는 점 주의: 요청은 `CORS → Prometheus → CallLog` 순으로 들어가고, 응답은 `CallLog → Prometheus → CORS` 순으로 나옵니다. 따라서 CallLog가 최종 status_code/duration을 정확히 본 뒤 Stream에 적재합니다.

`router_v1` (`api/v1/api.py`)은 6개 sub-router를 묶습니다:
```
/api/v1
  ├─ /user      (user.py)
  ├─ /auth      (auth.py)
  ├─ /chatbot   (call.py)
  ├─ /ban       (ban.py)
  ├─ /document  (document_router.py)
  └─ /admin     (admin_router.py)
```

---

## 3. 미들웨어 체인

### 3-1. `PrometheusMiddleware`
- `/metrics` 자체는 측정 제외
- 매 요청마다:
  1. `active_requests` Gauge inc
  2. `process_cpu_percent`, `process_memory_*` 갱신 (psutil)
  3. `call_next(request)` 실행 (실제 핸들러)
  4. duration 측정
  5. path 정규화 — 숫자 segment → `{id}` 치환 (카디널리티 보호)
  6. `request_count{method,endpoint,status}` inc
  7. `request_duration_seconds{method,endpoint}` observe
  8. **사용자 트래킹**: cookie `access_token`을 **JWT 서명 검증** 후 `sub` SHA-256 16자리로 해시 → `user_requests_total{user_id_hash,endpoint}` inc
  9. `active_requests` dec

> ⚠️ 서명 검증 없이 신뢰하면 메트릭에 임의 user_id 주입 가능 + 평문 sub는 ID 열거 위험. 두 가지 모두 막혀 있습니다.

### 3-2. `CallLogMiddleware`
- SKIP_PATHS: `/metrics`, `/docs`, `/openapi.json`, `/redoc`, `/favicon.ico`, `/static/*`
- 핵심 로직:
  ```
  start = perf_counter()
  response = await call_next(request)
  duration_ms = (perf_counter() - start) * 1000
  ```
- Redis Stream `stream:api_calls`에 다음 필드를 XADD:
  - `ts` (UTC ISO), `method`, `path`, `query[:200]`, `status_code`, `duration_ms`
  - `user_id` — cookie JWT를 **서명 미검증**으로 디코드한 `sub` (모니터링 표시용일 뿐 인증 결정에는 사용 X)
  - `client_ip` — `X-Forwarded-For` 첫 번째 또는 `request.client.host`
- `maxlen=1000`, `approximate=True` — capped stream, 메모리 무제한 증가 방지
- 모든 예외 swallow — 로깅 실패가 사용자 응답을 깨뜨리지 않게

---

## 4. 예외 정규화 핸들러

모든 응답을 **단일 포맷** `{error_code, message, path}` 로 통일.

| 핸들러 | 매칭 | error_code | 용도 |
|---|---|---|---|
| `base_custom_exception_handler` | `BaseCustomException` 자식 | 클래스 이름 (`UserNotFound`, `RedisFailGetData` 등) | 도메인 예외 |
| `http_exception_handler` | `StarletteHTTPException` (FastAPI `HTTPException` 포함) | `HTTP{status_code}` | 401/403/404/422 등 |
| `unhandled_exception_handler` | 그 외 모든 `Exception` | `UnhandledException` | 진짜 버그 — traceback을 stdout에 출력 |

프론트(`client.ts`)는 이 포맷 하나만 알면 됨:
- 401 → 자동 refresh interceptor
- 403 → forceLogout
- 그 외 → 토스트 메시지

---

## 5. 인증 토대 (JWT · 쿠키 · 비밀번호)

### 5-1. 비밀번호 해싱 (`core/security.py`)
```python
def hash_password(password: str) -> str:
    sha256_hash = hashlib.sha256(password.encode()).hexdigest()
    return pwd_context.hash(sha256_hash)        # bcrypt
```
- **2단계 해싱**: SHA-256 → bcrypt. bcrypt 72바이트 한계 회피 + 균등 분포.
- `verify_password`도 동일 순서로 검증.

### 5-2. JWT 발급
```python
create_jwt_token(user_id, type)
  → _create_token(data={"sub": user_id},
                  expires_delta=timedelta(minutes=...),
                  token_type="access" | "refresh")
  → jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)   # 기본 HS256
```
페이로드: `{sub, exp, type}`. type은 토큰 종류 식별 — refresh로 access 발급, 또는 그 반대 방어.

### 5-3. JWT 검증 (`verify_access_token`)
| 예외 | HTTP | 의도 |
|---|---|---|
| `jwt.ExpiredSignatureError` | **401** | 프론트 axios interceptor의 자동 refresh 트리거 |
| `jwt.InvalidTokenError` | **401** | 위조/형식 오류 |
| 그 외 | 500 (`UnexpectedReason`) | 진짜 버그만 |

⚠️ 과거에 모든 예외를 500으로 묶어 refresh가 안 됐던 회귀를 401로 분리.

### 5-4. 쿠키 정책 (`UserService.login_user`)
```
access_token, refresh_token 두 쿠키 동시 설정:
  httponly=True              # JS 접근 차단 (XSS 방어)
  secure=(ENV=="production") # 운영만 HTTPS 강제
  samesite="lax"             # CSRF 방어 + OAuth/링크 클릭 호환
  max_age = settings.*_TOKEN_EXPIRE_MINUTES * 60
```
로그인 시 refresh_token은 Redis에도 저장 (`save_token`) → `refresh_access_token` 호출 시 `is_valid_token(token)`으로 화이트리스트 검증. 로그아웃 시 `delete_token`으로 키 제거 (블랙리스트 효과).

### 5-5. 현재 사용자 추출 (`get_current_user`)
```python
async def get_current_user(
    access_token: str | None = Cookie(None),
    jwt_service: JwtAuthService = Depends(get_JwtAuthService),
) -> User:
    if not access_token: raise HTTPException(401, "로그인이 필요합니다.")
    return await jwt_service.verify_token_and_get_user(access_token)
       # → verify_access_token(token)
       # → payload.type == "access" 강제
       # → UserCRUD.get_by_user_id(payload.sub)
       # → User row 없으면 401
```

---

## 6. DI 컨테이너

`api/v1/depends.py`가 단일 진실 공급원입니다. 자세한 그래프는 `DEPENDENCY_MAP.md` §2 참조.

핵심 체인 요약:
```
get_db ─► get_*_crud/repo ─► get_*_service ─► (라우터 Depends)
get_redis ─► get_redis_client ─► get_jwt_repository / get_mail_crud
get_user_crud + get_jwt_repository ─► get_JwtAuthService ─► get_current_user
get_chatbot_repo + get_document_service + get_redis_client ─► get_chatbot_service
```

`get_db`는 `ENV=="production"`이면 MariaDB 세션(`database/mariadb_session.py`), 아니면 SQLite 세션(`database/local_develop_session.py`). 둘 다 async session, request 스코프 yield.

---

## 7. 엔드포인트 카탈로그

각 항목 포맷:
- **메서드 / 경로**
- **DI 체인**
- **호출 순서**: 핸들러 진입부터 응답까지 모든 함수 호출
- **분기**: 조건문/예외/fallback
- **트랜잭션**: DB commit/rollback 시점
- **외부 호출**: 다른 시스템(AI/SMTP/디스크/Redis) 접촉
- **응답**: 성공/실패 응답 형태

### 7.1 운영 / 관리자

#### `GET /metrics`
- **DI 체인**: 없음 (직접 `Request`)
- **호출 순서**:
  1. `request.client.host` → `METRICS_ALLOWED_IPS` 멤버십 체크
  2. 비매치면 `HTTPException(404, "Not Found")` — 존재 자체를 숨김
  3. 매치면 `generate_latest()` → `CONTENT_TYPE_LATEST`로 응답
- **분기**: IP whitelist 통과 여부
- **외부 호출**: prometheus_client in-memory 메트릭
- **응답**: text/plain prometheus exposition format

#### `GET /api/v1/admin/recent-calls`
- **DI 체인**: `verify_admin_token` (X-Admin-Token Header)
- **호출 순서**:
  1. `verify_admin_token` — `ADMIN_TOKEN` env 미설정 시 503, header 미일치 시 401
  2. `redis_client.xrevrange(STREAM_KEY, "+", since_id, count=limit)` — Redis Stream 역순 조회
  3. 각 엔트리 bytes → str 디코드
- **분기**: Redis 호출 실패 시 500
- **응답**: `{status, count, data:[{id, ts, method, path, ...}]}`

#### `GET /api/v1/admin/routing-snapshot`
- **DI 체인**: `verify_admin_token`
- **호출 순서**:
  1. `httpx.AsyncClient(timeout=10)` 생성
  2. `GET {SERVER_URL}/api/v1/admin/routing-snapshot` (AI 서버 프록시)
  3. `resp.raise_for_status()`
- **분기**: `httpx.HTTPError` → 502 (Bad Gateway)
- **응답**: AI 서버 JSON 그대로 반환

---

### 7.2 인증 (`/api/v1/auth/*`)

#### `POST /auth/login`
- **요청**: `OAuth2PasswordRequestForm` (username, password)
- **DI**: `get_user_service` (UserCRUD + JwtRepository)
- **호출 순서**:
  1. `UserService.login_user(response, user_id, user_pw)`
  2. `UserCRUD.get_by_user_id(user_id)` — 없으면 `UserNotFound` (404)
  3. `verify_password(user_pw, hashed_pw)` — 불일치 시 `InvalidPassword`
  4. `create_jwt_token(user_id, "access")` + `create_jwt_token(user_id, "refresh")`
  5. `JwtRepository.save_token(refresh, user_id)` → Redis `SET` with TTL
  6. `response.set_cookie` ×2 (access + refresh)
- **트랜잭션**: 없음 (read-only)
- **외부**: Redis 1회 SET
- **응답**: `UserLoginResponse(data: {user_id, nickname, last_name, first_name, email, register_date})`

#### `POST /auth/refresh`
- **요청**: refresh_token (Cookie)
- **DI**: `get_JwtAuthService`
- **호출 순서**:
  1. `JwtAuthService.refresh_access_token(response, token)`
  2. token 없으면 401
  3. `verify_access_token(token)` → 페이로드 추출 (401 또는 500)
  4. `JwtRepository.is_valid_token(token)` — Redis EXISTS 체크, false면 401 (이미 로그아웃)
  5. `payload.type == "refresh"` 강제
  6. `UserCRUD.get_by_user_id(payload.sub)` — 없으면 401
  7. 새 access_token 발급 + `response.set_cookie("access_token", ...)`
- **분기**: 4단계 각각이 fail-fast
- **외부**: Redis EXISTS

#### `POST /auth/logout`
- **요청**: access_token (Cookie)
- **DI**: `get_JwtAuthService`
- **호출 순서**:
  1. `JwtRepository.decode_jwt(token)` — `verify_signature=False` 가능 (이미 만료된 토큰도 폐기 가능하게)
  2. payload 없으면 401
  3. `JwtRepository.delete_token(token)` — Redis DEL
  4. `response.delete_cookie("access_token")` + `("refresh_token")`
- **예외**: Exception → `UserLogoutFail` (500), traceback stdout 출력

#### `POST /auth/checking_user_id`
- **DI**: `get_not_login_user_service` (JwtRepository 미주입)
- **호출 순서**:
  1. `UserService.check_id(user_id)` → `UserCRUD.get_by_user_id`
  2. 존재 → `UserIDCheckResponse(message="이미 가입되어 있는 ID 입니다.")`
  3. 미존재 → 빈 응답

#### `POST /auth/email` (인증 코드 발송 — 로그인 사용자)
- **DI**: `get_mail_service` (MailCRUD + UserCRUD + MailSender)
- **호출 순서**:
  1. `MailService.mail_generate(type, email, user_id)`
  2. `type_email(type, email, user_id)`:
     - `type=True` → `__request_email`: `UserCRUD.get_by_email` (회원가입 단계라 없어도 OK)
     - `type=False` → `__request_email_with_id`: 이메일과 user_id 일치 검증, 불일치 시 `NotMatchUserIdAndEmail`
  3. `send_verfification(email)`:
     - `MailCRUD.send_verification_nm(email)` — 6자리 코드 생성 후 Redis에 5분 TTL 저장
     - `__generate_msg(verify_num, email)` — MIME multipart + `email_html_body.get_html_data(verify_num)` HTML 본문
     - `MailSender.send_email(msg, email)` — aiosmtplib로 Gmail 전송
- **외부**: Redis SET (코드+TTL), SMTP 1회 발송
- **실패**: SMTP 실패 → `EmailSendError`

#### `POST /auth/email/verify`
- **DI**: `get_mail_service`
- **호출 순서**:
  1. `MailService.match_email(email, code)`
  2. `MailCRUD.match_email(email, code)` → Redis에서 코드 조회, 일치 시 키 삭제 (1회용)
  3. 불일치 → `InvalidEmailCheck` (401)
  4. `UserCRUD.get_by_email(email)` — 가입 사용자면 user_id 포함, 아니면 null

#### `POST /auth/generate_first_email` / `POST /auth/first_email`
- 비로그인 사용자 (가입 진행 중 또는 비밀번호 재설정) 용
- `get_not_login_mail_service`로 `UserCRUD` 없이 동작
- `first_email` 검증 성공 시 `MailCRUD.create_reset_token(email)` → UUID 토큰 발급 (15분 TTL Redis 저장) → 비밀번호 재설정 화면용

#### `POST /auth/team`  (팀 생성)
- **DI**: `get_team_service`, `get_current_user`
- **호출 순서**:
  1. `TeamService.generate_team_code(team_name, user_id)`
  2. `generate_code_user_id(user_id)` — bcrypt(user_id) hash 정규화 → 8자 대문자 코드
  3. `while True: TeamCRUD.find_team_by_team_code(code)` 충돌 시 `random_generate_code_user_id()` (UUID hex 8자)
  4. `TeamCRUD.register_team(team_code, team_name)` — Team row insert
  5. `TeamCRUD.register_team_user(team_code, user_id, leader=True)` — UserTeam row insert
  6. `core.document_path.create_team_directory(team_id, team_leader_id)` — `document/teams/{team_id}/{pending,published,members,...}/...` 디렉토리 생성
- **트랜잭션**: TeamCRUD 메서드 각각 commit
- **외부**: 디스크 디렉토리 생성

#### `POST /auth/team/participation`
- **호출 순서**:
  1. `TeamCRUD.find_team_by_team_code(code)` — 없으면 `TeamNotFound`
  2. `TeamCRUD.register_team_user(code, user_id, leader=False)`
  3. `create_user_directory(team_id, user_id)` — drafts/trash 폴더 보장
- **응답**: 팀명 + 본인 leader 여부

#### `PATCH /auth/team` (팀장이 멤버 강퇴)
- **호출 순서**:
  1. `TeamCRUD.check_is_leader(team_code, user_id)` — 미일치 시 `False` 반환 (현재는 그냥 false, TODO: 명시적 예외)
  2. `TeamCRUD.delete_team_member(team_code, delete_member)`
  3. `TeamCRUD.find_all_team_member(team_code)` → 갱신된 멤버 목록 반환

#### `DELETE /auth/team/{team_code}/quit`
- `TeamCRUD.delete_user_from_team` — 본인 탈퇴

---

### 7.3 사용자 (`/api/v1/user/*`)

#### `GET /user/me`
- **호출 순서**: `get_current_user` → `UserService.get_user_data` → `UserCRUD.get_by_user_id`
- **응답**: `UserMeResponse(data:{user_id,nickname,last_name,first_name,email,register_date})`

#### `POST /user/`  (회원가입)
- **호출 순서**:
  1. `UserService.create_user(user: UserCreate)`
  2. `UserCRUD.get_by_user_id(user.user_id)` — 존재 시 `UserAlradyExistsByUserID`
  3. `hash_password(user.user_pw)` (SHA-256 → bcrypt)
  4. `UserCRUD.set_user(user_data, hashed_pw)` — User row insert, commit, refresh
- **트랜잭션**: UserCRUD.set_user에서 단일 commit

#### `PATCH /user/me`
- `UserService.update_user(user: UserUpdate, current_user)` — `model_dump(exclude_unset=True)`로 부분 업데이트

#### `DELETE /user/me`
- `UserService.delete_user(current_user)` → `UserCRUD.delete_user(user_id)`

#### `POST /user/re-password`
- **요청**: `UserRePasswordRequest(reset_token, user_pw)`
- **호출 순서**:
  1. `MailCRUD.verify_reset_token(reset_token)` — Redis에서 토큰→email 매핑 조회 (1회용, 즉시 삭제), 만료/없음 시 None
  2. None이면 401 (`HTTPException`)
  3. `UserService.register_re_password_by_email(email, user_pw)` → `UserCRUD.get_by_email` → `re_password_edit` (hash_password 후 update)

#### `POST /user/temp_profile` / `POST /user/profile_image` / `GET /user/profile_image/{path}`
- 프로필 이미지 임시 저장 → 확정 저장 → 조회 흐름
- `core/profile_path.py`의 `save_temp_image`, `save_profile_image`, `delete_temp_file`로 디스크 처리
- 이전 파일이 있으면 함께 정리

#### `GET /user/team`
- `TeamService.get_all_team_name_by_user_id` → `TeamCRUD.find_all_team_by_user_id`
- UserTeam join → 가입한 모든 팀 + leader 여부

---

### 7.4 금칙어 (`/api/v1/ban/*`)

모든 엔드포인트는 **팀장만** 사용 가능 — `BanRepository.check_team_leader(user_id)`로 검증, 실패 시 `NotMatchTeamLeader` (403).

#### `POST /ban/ban_word_list`
- **요청**: `CreateBanListRequest(ban_word_list:list[str], ban_context:str)`
- **호출 순서**:
  1. `check_team_leader` 검증
  2. `ban_word_list` 비어있지 않으면 `BanRepository.create_banlist_word`
  3. `ban_context` 비어있지 않으면 `BanRepository.create_banlist_context`
- **트랜잭션**: 각 메서드에서 개별 commit
- **응답**: `BanGenerateResponse(success, ban_list, ban_context)`

#### `POST /ban/ban_word_list/ban_word` (단건 추가)
- `BanRepository.insert_ban_word(approver_id, new_words)` — JSON 컬럼 append + flag_modified

#### `PATCH /ban/ban_word/list`
- `BanRepository.update_ban_word(approver_id, ban_word)` — JSON 컬럼 통째 교체

---

### 7.5 문서 (`/api/v1/document/*`)

#### `POST /document/upload`  (★ 단일 파일 업로드 — atomic)
- **DI**: `get_team_service`, `get_current_user`, `get_db`
- **호출 순서**:
  1. 파일명 sanitize: `Path(filename).name` → 경로 구분자 제거
  2. 확장자 검증: `.pdf .docx .xlsx .md .txt` 외엔 400
  3. `TeamService.get_team_code_by_team_name(team_name)` — 미존재 404
  4. `TeamService.get_leader_id_by_team_code(team_id)` — approver_id 결정
  5. `core.document_path.get_user_draft_upload_path(team_id, user_id, filename)` — 저장 경로 결정
  6. `partial_path = save_path + ".partial"`
  7. **파일 스트리밍 쓰기** (1MB 청크):
     - `open(partial, "wb")` → `while chunk := await file.read(1MB)` → `total += len`
     - `total > 50MB` 초과 시 413 + partial unlink
     - `f.flush()` → `os.fsync(f.fileno())`
  8. `os.replace(partial, save_path)` — **POSIX atomic rename**
  9. **DB 단일 트랜잭션**:
     - `db.add(Document(title, file_path, extension, status="pending"))`
     - `db.flush()` → id 확보
     - `db.add(DocumentRelation(document_id, team_id, creator_id, approver_id))`
     - `db.commit()` + `db.refresh(new_doc)`
     - 실패 시 `save_path.unlink()` + `db.rollback()` (고아 파일 방지)
  10. `BackgroundTasks.add_task(run_extraction_pipeline, db, new_doc.id)` — 응답 블로킹 X
  11. `_touch_recent_document(db, user_id, doc_id)` — RecentDocument upsert (실패 무음)
- **응답**: 생성된 Document row 그대로
- **외부**: 디스크 atomic write, DB, (백그라운드) LlamaCloud/PyMuPDF/AI 서버 — §8.1 참조

#### `POST /document/summarize`  (★ 멀티 파일 + 채팅 query — §8.2 참조)
- **요청 (multipart)**: `files:list[UploadFile]`, `query:str`, `team_name:str`, `doc_types:list[str]`
- **호출 순서**:
  1. files 비었으면 400, query 빈 문자열이면 400
  2. `TeamService.get_team_code_by_team_name` + `get_leader_id_by_team_code`
  3. `run_summarize_pipeline(db, files, query, team_id, user_id, approver_id, doc_types)` 실행 (§8.2)
     - `ValueError` → 400, `RuntimeError`(ANTHROPIC_API_KEY 미설정) → 503, 그 외 → 500
  4. `_touch_recent_document` — 최근 목록에 즉시 표시
- **응답**: `{status:"success", data:{document_id, title}}`
- **트랜잭션**: 파이프라인 내부에서 단일 commit + 실패 시 rollback + sidecar unlink

#### `POST /document/all`  (전체 목록)
- `DocumentService.get_all_list(user_id)` → `DocumentRepository.get_all_document_list`
- 복잡한 join: Document × DocumentRelation × RecentDocument(outer) × UserTeam(leader) × User(LeaderProfile) × Team
- `is_delete=False AND creator_id=user_id` 필터
- 응답: 문서 목록 + 팀명 + 팀장 닉네임 + 최근 접근 시각

#### `POST /document/recent`
- `DocumentService.get_recent_list(user_id)`:
  1. `DocumentRepository.get_recent_list_by_user_id` — RecentDocument join
  2. 반환된 file_path에서 `teams/{team_id}/...` 패턴 추출 → 각 team_id마다 `create_user_directory` 호출 (drafts/trash 폴더 보장 — UX 보강)
  3. `RecentDocumentResponse`

#### `GET /document/trash` / `DELETE /document/trash`
- **GET**: `DocumentService.get_trash_list` → `DocumentRepository.get_trash_file_path` (`is_delete=True AND user_id in AllTrashDocument`)
- **DELETE**:
  1. `asyncio.gather(*[chatbot_service.delete_dialog_by_document(id) for id in document_id], return_exceptions=True)` — 챗봇 세션 정리 일부 실패해도 계속
  2. `DocumentService.delete_document_in_trash(user_id, document_id)` →
     - `DocumentRepository.delete_document_in_trash`:
       1. 파일 경로들 조회
       2. **모든 파일 먼저 unlink 시도** — 한 개라도 실패하면 `InternalServerError` 500 (DB 미변경)
       3. 모두 성공 시 다중 delete:
          - `AllTrashDocument`, `DocumentRelation`, `RecentDocument`, `DocumentProfile`, `PDFDocumentMetaData`
          - `source_document_id IN (ids)`인 복사본 → `source_document_id=NULL` 처리 (dangling 방지)
          - `Document` 본체
       4. 단일 commit, 예외 시 rollback

#### `GET /document/{id}`
- **DI**: `get_current_user`, `get_document_service`, `get_db`
- **호출 순서**:
  1. `_require_document_access(service, user_id, document_id)`:
     - `DocumentRepository.check_document_access(user_id, document_id)` — creator/team 멤버 모두 허용
     - 미허용 시 **404** (존재 자체 노출 X — IDOR 방어)
  2. `DocumentRepository.get_document_by_id(document_id)`
  3. `_touch_recent_document(db, user_id, document_id)` — RecentDocument upsert (실패 무음)
- **응답**: `{status, data: {id, title, file_path, extension, status, extracted_data, register_date, source_document_id}}`

#### `GET /document/{id}/profile`
- 접근 권한 검증 → `DocumentRepository.get_document_profile` (DocumentProfile.profile_data JSON)
- 없으면 404 "해당 문서의 프로파일이 없습니다."

#### `GET /document/{id}/leader-style`
- 접근 권한 검증
- `DocumentRepository.get_approver_id_by_document(document_id)` — 없으면 `has_data=False`
- `select(ApproverPreference).where(approver_id=...)` — 없으면 `has_data=False`
- `accumulated_data` 파싱:
  - `avg_margins` → `{top, bottom, left, right}` 정수 반올림 (모두 0이면 None)
  - `common_page_sizes[0]` → `{width, height}` (소수 1자리)
  - `top_fonts[0].name` → `fontFamily` (Quill 키)
  - `text_style` → `{dominantTone, politenessLevel, preferredDateFormat, preferredListFormat}`
- **응답**: `{status, has_data, approver_id, data:{margins, fontFamily, pageSize, approvedDocumentCount, textStyleSummary}}`

#### `GET /document/{id}/approved-list`
- 접근 권한 + `get_team_id_by_document` → 같은 팀의 승인된 문서 목록 (최신순)
- `default_ref_id` = 가장 최근 승인 문서 id (레퍼런스 자동 선택용)

#### `POST /document/{id}/evaluate`
- **호출 순서**:
  1. 입력 문서 권한 검증
  2. `get_document_profile(document_id)` (inp_profile)
  3. `ref_document_id` body에 있으면 그 문서 권한 검증, 없으면 `get_latest_approved_document(team_id)`
  4. `get_document_profile(ref_document_id)` (ref_profile)
- **외부**: TODO — 평가 서버 HTTP 호출 (현재 placeholder, payload만 반환)

#### `POST /document/approve/{id}`
- **호출 순서**:
  1. `Document` 조회 → `status != "completed"` 시 400
  2. `DocumentRelation` 조회 → 없으면 404
  3. `approver_id == user.user_id` 강제 → 아니면 403
  4. `ApproverPreference` 조회
  5. `DocumentProfile.profile_data` 조회 (있으면)
  6. `preference_service.merge_accumulated_data(existing, new_extracted, new_profile_data)` 호출
     - 시각 스타일: 여백/폰트/페이지 크기 누적
     - 텍스트 스타일: 톤/어휘/형식/구조 누적
  7. ApproverPreference upsert + `last_updated=utcnow()` + `total_approved_count` 증가
  8. `doc.status = "approved"`
  9. 단일 `db.commit()` (실패 시 rollback)
- **응답**: `{status, message}`

#### `GET /document/preference/{approver_id}`
- 본인의 누적 데이터만 조회 가능 (다른 사람 → 403)
- ApproverPreference.accumulated_data 그대로 반환

#### `PATCH /document/{id}/trash`  (휴지통 이동)
- `DocumentService.move_to_trash(document_id, user_id)`:
  1. `check_document_writer` — 작성자만 가능, 아니면 `DocumentAccessDenied` 403
  2. `get_file_path_and_team_id` — 미존재 시 `DocumentPathError` 404
  3. `core.document_path.move_file_to_user_trash(source_path, team_id, user_id)` — UUID prefix로 trash 디렉토리 이동 (충돌 방지)
  4. **단일 트랜잭션** `move_to_trash_atomic`:
     - `Document.file_path` 갱신 + `is_delete=True`
     - `AllTrashDocument` insert
     - 실패 시 파일 원복 (`shutil.move` 역방향) + raise

#### `PATCH /document/{id}/restore`
- 대칭 동작 — `restore_file_from_user_trash` + `restore_from_trash_atomic` (is_delete=False, file_path 갱신, AllTrashDocument 제거)

#### `GET /document/{id}/approver-style`
- `DocumentService.get_style_profile_by_document` →
  - `get_approver_id_by_document` → 없으면 None
  - `get_approver_preference(approver_id)` → 없으면 None
  - `preference_service.format_style_profile(accumulated)` — 누적 데이터를 자연어 가이드 문장으로 직렬화
- 편집 시작 시 챗봇 컨텍스트로 활용

#### `PATCH /document/{id}/start-editing`
- **호출 순서**:
  1. `get_file_path_and_team_id` 조회
  2. `get_document_by_id` (원본)
  3. `core.document_path.copy_file_to_user_drafts(source_path, team_id, user_id)` — 매번 새 복사본 생성 (의도된 동시 편집 회피)
  4. `DocumentRepository.create_copy_document(title, file_path, extension, extracted_data, source_document_id)` — 새 Document row
  5. `get_document_relation(원본 id)` → approver_id 상속
  6. `create_document_relation(copy_doc.id, team_id, creator_id=user_id, approver_id=상속)`
  7. `get_document_profile_row(원본)` 있으면 `save_document_profile(copy_doc.id, profile_data, version)` — 즉시 평가 가능하도록 복사
- **응답**: `{copy_document_id, source_document_id, file_path}`

#### `PATCH /document/{id}/content`
- **호출 순서**:
  1. `check_document_writer(user_id, document_id)` — creator만 편집 가능, 미통과 시 404 (IDOR 방어)
  2. `get_document_by_id(document_id)` — 없으면 404
  3. body에 `delta_document` 없으면 400
  4. `title` 옵션: trim 후 빈문자열 400, 200자 초과 400, 통과 시 `doc.title = title`
  5. `doc.extracted_data["delta_document"] = delta_document`
  6. `flag_modified(doc, "extracted_data")` — JSON 필드 변경 SQLAlchemy 명시
  7. `db.commit()`

#### `PATCH /document/{id}/status`
- `DocumentService.release_editing(document_id, user_id, new_status)` → `set_document_workflow_status(doc_id, new_status)` — status = "pending" | "approved"

---

### 7.6 챗봇 프록시 (`/api/v1/chatbot/*`)

백엔드는 **AI 서버의 게이트웨이**이며, 다음을 자동 주입:
- 문서의 **승인자 스타일 프로필** (있으면)
- 팀장이 정한 **금칙어 리스트** + **금칙 컨텍스트**

#### `POST /chatbot/call/chatbot/{document_id}`  (통합 진입점)
- **요청**: `ChatbotCallRequest(action, query, document(html), delta_document, json_document, topic_id, negative_id, style_profile?, ban_word_list?, ban_context?)` + query param `session_id?`
- **DI**: `get_chatbot_service`, `get_document_service`, `get_ban_repo`, `get_current_user`
- **호출 순서**:
  1. **컨텍스트 자동 주입** (document_id가 숫자일 때만):
     - `DocumentRepository.get_approver_id_by_document(int(document_id))`
     - approver_id 있으면:
       - `style_profile` 미지정 시 `DocumentService.get_style_profile_by_document` 호출
       - `ban_word_list` 미지정 시 `BanRepository.get_ban_word_list(approver_id)`
       - `ban_context` 미지정 시 `BanRepository.get_ban_context(approver_id)`
     - 실패는 warning만 — 챗봇 호출 자체는 막지 않음
  2. `ChatBotService.request_llm(...)` (자세히 §7.6-A)
  3. 예외 발생 시 **200 + `{status:"error", response_type:"exception"}`** 응답 — 프론트 UX 끊김 방지

#### §7.6-A. `ChatBotService.request_llm` 내부 흐름
```
1. session_key 구성:
   document_session_id = session_id or uuid4()
   session_key = f"{user_id}:{document_id}:{document_session_id}"
   chatbot_redis_key = f"dialog:{session_key}"

2. [Redis] 유저 메시지 right_push:
   {role:"user", content: delta_document or query or "Action: {action}",
    action, timestamp}

3. AI 서버 POST {SERVER_URL}/api/v1/chatbot/request:
   ChatbotCallRequest(action, thread_id=session_key, query, document, ...,
                      style_profile, ban_word_list, ban_context)
   httpx shared client (max_connections=20, timeout=300s)

4. response_type 정규화:
   "selection_negative_sentence" / "selection_negative_topic"
   → "negative_selection"
   serialize_llm_data(response_type, result.data):
   - "selection_main_topic" → ChatbotMainTopicData(final_response[], reference_sources[])
   - "negative_selection"   → ChatbotNegativeSelectionData(
                                negative_sentence_list, negative_id_list,
                                negative_sentence_reason, highlighted_delta)
                              highlighted_delta 없으면 highlighted_html → html_to_delta 변환
   - "final_edit"/"edit_document":
       fr이 dict("ops"키) → 그대로
       fr이 str → html_to_delta(fr)
       removed_sentences, edited_sentences 함께 추출
   - 그 외 → ChatbotExceptionData

5. ★ 팀장 스타일 후처리 (응답 가공):
   조건: response_type ∈ {"final_edit","edit_document"}
        AND _is_leader_style_request(query)  # §9.3 트리거 패턴
        AND document_id.isdigit()
   동작:
     _fetch_leader_style_hints(int(document_id))
       → approver_id 조회
       → ApproverPreference.accumulated_data 조회
       → format_hints = {font: top_fonts[0].name}
       → pdf_style_hint = {margins, pageSize}
     serialized_data["format_hints"] = format_hints
     serialized_data["pdf_style_hint"] = pdf_style_hint
   실패는 warning만 — 본 응답은 정상 반환

6. [Redis] AI 메시지 right_push:
   {role:"assistant", response_type, content:serialized_data, title, timestamp}

7. 세션 영속화 (DB):
   if action == "first" AND not check_session_exists(session_key):
     ChatbotRepository.generate_chat_session(session_id=session_key,
                                              user_id, document_id, title)

8. serialized_data["session_id"] = document_session_id 주입

9. ChatbotResponse(status, response_type, data, message, title, session_id)
```
- **예외 분기**:
  | 예외 | response_type | message |
  |---|---|---|
  | `httpx.TimeoutException` | `timeout` | "AI 서버 응답 타임아웃 (60초)" |
  | `httpx.ConnectError` | `connection_error` | "AI 서버에 연결할 수 없습니다" |
  | `httpx.HTTPStatusError` | `ai_server_error` | "AI 서버 오류: {status}" |
  | `json.JSONDecodeError` | `invalid_response` | "AI 서버 응답 형식 오류" |
  | 그 외 | `exception` | str(e) |
  모두 200 + `_build_exception_response`로 정규화

#### `POST /chatbot/call` (후속 액션)
- query param: `session_id` (필수), `document_id` (기본 "temp_doc")
- body: `FollowUpCallRequest(action: "selection_main_topic"|"selection_negative_topic", topic_id?, negative_id?)`
- 동일 `request_llm` 호출 — 같은 session_id로 멀티턴 유지

#### `POST /chatbot/editor`
- **요청**: `EditorSelectionRequest`
- **호출 순서**:
  1. `ChatBotService.request_editor_selection(request, user_id)`
  2. payload에 `schema_version="1.0"` 자동 주입 (AI editor-delta flow 진입 조건)
  3. `POST {SERVER_URL}/api/v1/chatbot/editor/request`
- **예외**: 모두 `{operation:"error", edits:[], explain:...}` 200 응답

#### `GET /chatbot/sessions/{document_id}`
- `ChatbotRepository.get_sessions_by_document(user_id, document_id)` — ChatbotSession 최신순

#### `GET /chatbot/history/{document_id}?session_id=...`
- `ChatbotService.get_response_list(user_id, document_id, session_id, max_items=200)`
- Redis `dialog:{user_id}:{document_id}:{session_id}` 키에서 lrange
- 200건 초과 시 최근 200건만 (메모리 보호)
- JSON 파싱 실패 항목은 원본 그대로

---

## 8. 백그라운드 파이프라인

### 8.1 단일 업로드 후 — `run_extraction_pipeline(db, doc_id)`

업로드 후 `BackgroundTasks`로 비동기 실행. 응답은 이미 사용자에게 갔으므로 실패해도 사용자 흐름은 안 깨짐.

```
1. select(Document).where(id=doc_id) → 없으면 종료 (로그)

2. asyncio.to_thread(_process_pdf_sync, doc.file_path):
   a) _extract_text_with_llamaparse(file_path):
        LLAMA_CLOUD_API_KEY 있으면 LlamaParse premium_mode=True, language="ko"
        → markdown 추출, 수식 LaTeX 변환 + 표/이미지 정확도
        실패/키 없음 → "" 반환 → 호출부에서 PyMuPDF fallback
   b) PyMuPDF fallback:
        _extract_text_with_pymupdf — 페이지별 본문 텍스트
        사이드바 블록 감지 (arxiv 등) — 가장자리 세로 텍스트 제외
        수학 폰트 감지 → 수식 영역 OCR(_ocr_math_via_ai)
        표 추출 (pdfplumber) → markdown 변환
   c) 메타데이터 (페이지 수, 공통 폰트, 평균 마진, 구조)
   d) {text, summary?, total_pages, common_fonts, structure, has_text:bool, ...}

3. doc.extracted_data = extraction_result
   doc.status = "completed" if has_text else "ocr_process"
   db.commit()                # 핵심 데이터 먼저 확정

4. has_text=True 일 때 Vector DB:
   TextProcessor.split_text(full_text) → 청크
   asyncio.to_thread(EmbeddingProvider.get_embeddings, chunks)
   VectorRepository.add_documents(doc_id, embeddings, chunks)
   실패 → status="vector_failed" 별도 commit (RDB는 유지)

5. has_text=True 일 때 Profile:
   _build_and_save_profile(db, doc_id, text):
     httpx POST {SERVER_URL}/api/v1/evaluator/build-profile  body={text}
     timeout=60s
     응답 data → DocumentProfile upsert (existing 있으면 flag_modified, 없으면 insert)
   실패 → rollback + status="profile_failed" commit

6. 외부 예외 시 status="failed" 별도 commit
```

벡터 저장의 동시성: `vector_repo`는 `asyncio.Lock` + atomic write + 롤백 (DEPENDENCY_MAP §1 참조).

### 8.2 멀티 업로드 요약 — `run_summarize_pipeline(...)`

5단계 + Stage 2.5(Map). 자세한 흐름은 `DEPENDENCY_MAP.md` §7-2 참조. 여기서는 코드 레벨 분기만 명시:

```
Stage 1. save_uploaded_files(files, team_id, user_id):
  for upload in files:
    safe_filename = Path(filename).name
    ext in {.pdf .docx .txt .md} 외엔 ValueError
    save_path 결정 → partial → 1MB 청크 read → total>50MB ValueError
    f.flush() + os.fsync → os.replace(partial, save_path)
    saved.append({filename, ext, save_path})
  실패 시 saved 전부 unlink

Stage 2. build_documents_payload(saved):
  ext별 텍스트 추출:
    .pdf  → PyMuPDF (fitz.open → page.get_text("text"))
    .txt .md → open(encoding="utf-8", errors="ignore").read()
    .docx → "" (확장 여지)
  _PER_DOC_TEXT_LIMIT=200_000 자 truncate
  [{filename, text}]

  검증: 전체 payload 텍스트가 다 빈문자열이면 ValueError

Stage 2.5. map_summarize(payload, query, doc_types):  # gemini_summarizer.py
  API 키 (GEMINI_API_KEY 또는 GOOGLE_API_KEY) 없으면:
    map 스킵 → 원본 단일 섹션 fallback 반환

  genai.configure(api_key)
  doc_types 정규화 (길이 보정, 미지정은 "general")
  asyncio.Semaphore(3) 병렬

  _process_one(api_key, query, doc, doc_type):
    raw_text 빈 문자열이면 sections=[] 반환
    doc_type 미지원이면 "general" fallback
    model = GenerativeModel(_GEMINI_MODEL,
                             system_instruction=_PROMPTS[doc_type])
    text = _smart_truncate(raw_text, 25_000)  # 앞 70% + 뒤 30%
    user_msg = "[사용자 질의]\n{query}\n\n[파일명]\n{filename}\n\n[파일 내용]\n{text}"
    재시도 (max=1, 6s backoff): 429/503/ResourceExhausted만
    config: temperature=0.2, max_output_tokens=8192,
            response_mime_type="application/json", timeout=60s
    응답 → _extract_json (코드펜스/잡설 방어)
    → _normalize_to_sections(parsed, doc_type, raw_text):
        template:        section_headers 리스트 → [{heading, content:""}, ...] is_template=True
        general:         summary 문자열 → [{heading:"요약", content:summary}]
        paper/meeting/official_report: sections 그대로
        실패/누락 → general fallback [{heading:"본문", content:raw_text}]
    호출 자체 실패 → general fallback 동일

  return [{filename, doc_type, sections, is_template}, ...]

Stage 3. SummarizeService.summarize(documents, query):  # summarize_service.py
  ANTHROPIC_API_KEY 없으면 RuntimeError → 라우터에서 503
  _build_user_message(documents, query):
    query 빈문자열이면 "첨부된 문서들의 전반 핵심을 종합 요약해주세요."
    template_count 계산
    각 doc:  ===== 문서 {i} (doc_type={t})[label]: {filename} =====
              [k] {heading}
                  {content}  (문서당 누적 60,000자 한도)
    꼬리: "위 입력을 보고 SYSTEM_PROMPT의 [모드 결정] 규칙대로..."
  anthropic.Anthropic().messages.create(
    model="claude-sonnet-4-5", max_tokens=8192,
    system=SYSTEM_PROMPT (§9.2), messages=[{role:user, content:user_message}])
  응답 text concat → _extract_json_object (코드펜스 제거, 첫 { ~ 마지막 } 추출)
  parsed에 "blocks" 없으면 ValueError, blocks가 list 아니면 ValueError
  title 기본값 "요약 문서"
  return {title, blocks:[...]}

Stage 4. summary_json_to_delta(summary_json):  # summary_delta_converter.py
  blocks → Quill Delta ops:
    heading.level → header attribute
    paragraph.runs → 각 run에 bold/italic 적용
    bullet_list / ordered_list → list attribute
    table → table-better 호환 ops
    blockquote / divider → 해당 attribute

Stage 5. _save_delta_sidecar + DB commit:
  sidecar = summary_<uuid>.json → get_user_draft_upload_path → fs write (json.dump)
  Document(title, file_path=sidecar_db_path, extension="json", status="completed",
           extracted_data={delta_document: delta})
  db.add → db.flush → DocumentRelation insert → db.commit → db.refresh
  실패 시 sidecar unlink + db.rollback (원본 업로드 파일은 사용자 자료라 유지)

→ {document_id, title, delta_document}
```

---

## 9. LLM 프롬프트 전문

### 9.1 Gemini doc_type별 추출 프롬프트 (`service/document/gemini_summarizer.py:_PROMPTS`)

> 5개 doc_type 모두 **JSON 객체 1개만 출력, 코드펜스/설명/주석 금지, 원문에 없는 사실 생성 금지** 가 공통 규칙. 출력 스키마는 타입마다 다름.

#### 9.1-① `template`
```
당신은 양식/템플릿 문서에서 **구조 골격만** 추출하는 보조자입니다.
사용자는 이 양식의 형식을 따라 다른 문서들의 내용을 채워 결과물을 만들려고 합니다.

== 추출 규칙 ==
- 양식의 각 섹션/단계/표/목록의 **헤더(제목)만 순서대로** 뽑습니다.
- 빈 칸/플레이스홀더("___", "(   )", "{날짜}", "○○○" 등)는 결과에 포함하지 않습니다.
- 예시 콘텐츠/예시 도메인(예: "ML/DL/GPT 비교"가 예시로 박혀있어도)은 포함하지 않습니다.
- 평가 기준/배점/작성 가이드 같은 부가 섹션이 있으면 그것도 헤더에 포함합니다.
- 양식 안에 여러 하위 양식이 있으면 가장 메인으로 보이는 하나만 선택합니다.

== 출력 형식 (엄수) ==
유효한 JSON 객체 **하나만** 출력. 코드펜스/설명/주석 금지. 첫 문자 `{`, 마지막 문자 `}`.

{"doc_type": "template", "section_headers": ["1. 제목", "2. 개요", "3. 본론", "4. 결론"]}
```

#### 9.1-② `paper`
```
당신은 학술 논문에서 자연 섹션을 추출하는 보조자입니다.

== 추출 규칙 ==
- 논문의 실제 섹션 구조를 따라 분해합니다
  (Abstract / Introduction / Related Work / Method / Results / Conclusion 등 — 논문에 실제로 있는 것만).
- 각 섹션의 핵심 내용을 3~7문장으로 압축합니다.
- 숫자/모델명/데이터셋 이름/저자명/벤치마크 명은 원문 그대로 보존합니다.
- 원문에 없는 사실은 절대 만들지 않습니다.
- 5~8개 섹션이 일반적입니다. 너무 잘게 쪼개거나 1~2개로 뭉치지 않습니다.

== 출력 형식 (엄수) ==
{"doc_type": "paper", "sections": [
  {"heading": "Abstract", "content": "..."},
  {"heading": "Method", "content": "..."}
]}
```

#### 9.1-③ `meeting`
```
당신은 회의록에서 고정 항목을 추출하는 보조자입니다.

== 추출 규칙 ==
- 아래 5개 헤더로 **고정** 추출합니다.
- 각 항목 content는 원문 기반 3~6문장.
- 원문에 해당 정보가 없으면 content를 "(원문에 명시되지 않음)" 으로 둡니다. 만들어내지 않습니다.

== 출력 형식 (엄수) ==
{"doc_type": "meeting", "sections": [
  {"heading": "일시·참석자", "content": "..."},
  {"heading": "안건", "content": "..."},
  {"heading": "논의 내용", "content": "..."},
  {"heading": "결정 사항", "content": "..."},
  {"heading": "향후 일정", "content": "..."}
]}
```

#### 9.1-④ `official_report`
```
당신은 공문 또는 보고서에서 핵심 항목을 추출하는 보조자입니다.

== 추출 규칙 ==
- 아래 4개 헤더로 **고정** 추출합니다.
- 각 항목 content는 3~7문장. 본문은 좀 더 길어도 됩니다.
- 원문에 정보가 없으면 "(원문에 명시되지 않음)" 으로 둡니다.

== 출력 형식 (엄수) ==
{"doc_type": "official_report", "sections": [
  {"heading": "제목·발신/수신", "content": "..."},
  {"heading": "개요·배경", "content": "..."},
  {"heading": "본문", "content": "..."},
  {"heading": "결론·요청사항", "content": "..."}
]}
```

#### 9.1-⑤ `general`
```
당신은 임의 문서의 핵심을 압축 요약하는 보조자입니다.

== 추출 규칙 ==
- 사용자 질의와 관련된 내용을 우선해 압축합니다.
- 분량은 원본의 1/5 ~ 1/10 수준.
- 숫자/고유명사/인용은 원문 보존.
- 원문에 없는 사실 만들지 않음.

== 출력 형식 (엄수) ==
{"doc_type": "general", "summary": "..."}
```

#### 9.1 호출 설정
```
_GEMINI_MODEL = "gemini-2.5-flash"
_MAX_TEXT_CHARS = 25_000
_GEMINI_TIMEOUT_SEC = 60.0
_GEMINI_MAX_RETRIES = 1
_GEMINI_CONCURRENCY = 3
_GENERATION_CONFIG = {
    "temperature": 0.2,
    "max_output_tokens": 8192,
    "response_mime_type": "application/json",
}
```
재시도 조건: 응답 문자열에 `"429"` / `"ResourceExhausted"` / `"503"` 포함 시만 6초 backoff 후 1회.

### 9.2 Claude reduce SYSTEM_PROMPT (`service/document/summarize_service.py:SYSTEM_PROMPT`)

```
당신은 사용자가 첨부한 여러 문서를 받아 한 편의 깔끔한 결과 문서를 만드는 어시스턴트입니다.

[입력 구조]
각 문서는 다음 형태의 사전구조 데이터로 들어옵니다 (텍스트가 아닌 sections로 분해된 상태):
  - doc_type: "template" | "paper" | "meeting" | "official_report" | "general" 중 하나 — 사용자가 명시 지정
  - sections: [{heading, content}, ...] — 해당 doc_type 추출기가 뽑은 섹션 리스트
  - is_template: true 인 문서는 골격 양식 — content는 비어있고 heading만 의미가 있음

[출력 형식]
설명·코드펜스·앞뒤 잡담 없이 유효한 JSON 객체 **하나만** 출력합니다.

{
  "title": "결과 문서의 제목 (짧고 명확하게)",
  "blocks": [
    {"type":"heading","level":1|2|3,"text":"..."},
    {"type":"paragraph","runs":[{"text":"...","bold":false,"italic":false}, ...]},
    {"type":"bullet_list","items":["...","..."]},
    {"type":"ordered_list","items":["...","..."]},
    {"type":"table","rows":[["헤더1","헤더2"],["값1","값2"]]},
    {"type":"blockquote","text":"..."},
    {"type":"divider"}
  ]
}

[모드 결정]
입력에 doc_type="template" 문서가 있는지에 따라 동작이 달라집니다.

(1) **양식 모드** — 입력에 doc_type="template" 문서가 1개 이상 있을 때
    → 사용자가 명시적으로 양식 파일을 지정한 케이스이므로 무조건 양식 모드.

(2) **일반 모드** — 양식 문서가 없을 때
    → 자유 형식 종합 요약.

[양식 모드 규칙]
- 양식 문서의 sections 헤더를 **결과 문서의 골격으로 사용**한다. **순서·구조·항목 개수는 보존**하되,
  **텍스트는 실제 입력 문서 도메인에 맞게 자연스럽게 재표현**해도 된다.
  예: 양식 헤딩이 "질문 1. ML → DL → GPT 발전 과정"이고 실제 입력이 LLM 논문 2편이면
  → "질문 1. 두 시스템이 다루는 기술적 도전" 같이 도메인에 맞게 일반화/재표현.
  단 양식이 "Part 1: 핵심 비교 표" 처럼 카테고리 명확한 라벨이면 그대로 둔다.
- 양식이 아닌 문서들(paper / meeting / official_report / general)의 sections content를 양식의 각 섹션에
  **적절히 배치**한다. 매핑 기준: 헤딩 의미 유사도(양식의 "본론"엔 paper의 "Method"·"Results",
  official_report의 "본문" 등).
- 양식 안의 빈 칸/플레이스홀더/가이드 문구("○○○ 부분에 작성", "이 항목에는 ___" 등)는 결과에 옮기지 않는다.
- **양식의 예시 도메인 콘텐츠 절대 금지.** 양식이 "ML/DL/GPT 비교"를 예시로 보여주더라도, 실제 입력
  문서 도메인이 다르면 그 예시는 결과에 일절 등장 X. 예시 도메인의 흔적(특정 모델명, 알고리즘명,
  성찰 예문 등)도 모두 제거.
- **양식의 메타·채점 섹션은 결과에 포함하지 않는다.** 다음에 해당하면 결과물에서 제외:
  · 평가 기준 / 채점 기준 / 배점표 / 루브릭
  · 제출 안내 / 작성 가이드 / 분량 제한 / 마감일
  · 양식 사용 안내 / 표기 규칙 / 파일명 규칙 등
  이런 섹션은 양식을 채우는 "콘텐츠 슬롯"이 아니라 양식 자체의 메타 정보임.
- **양식의 도메인 색채는 최대한 낮춘다.** 다음 표현은 결과물에서 일반화하거나 생략:
  · "Week N 과제", "○○학과 OO학년" 등 학사 운영 라벨 → 생략하거나 결과물 맥락에 맞는 일반 표현으로
  · "본 과제는 ~을 목표로 합니다" 같은 양식 안내 문구 → 도메인에 맞게 재작성 또는 생략
- 양식이 명시적으로 요구하지 않는 한 "TL;DR" 섹션·"비교표 적극 생성" 규칙을 강제로 추가하지 않는다.
- 양식 골격에 안 맞는 내용이 있으면 가장 가까운 섹션에 흡수하거나 양식 마지막에 "기타" 섹션으로 둔다.

[일반 모드 규칙]
- 최상단에 H1으로 전체 제목.
- "핵심 요약 (TL;DR)" H2 섹션 (3~5개 bullet_list).
- 본문은 H2/H3로 큰 섹션 분할.
- 여러 문서면 비교/대조 표(table) 1개 이상 적극 생성.

[공통 톤/내용 규칙]
- 사용자 질의(query)에 정확히 답하는 방향으로 구성. 무관한 내용은 생략.
- 숫자·금액·날짜·고유명사·인용은 원문 sections 그대로 보존, 만들어내지 않음.
- 표 첫 행은 헤더. paragraph runs는 인라인 강조용 (강조 없으면 1개).
- heading level 1~3.

[중요]
- 출력은 반드시 유효한 JSON 객체 하나만. 코드펜스(```), 앞뒤 설명, 사과 문구 금지.
```

호출 설정:
```
_DEFAULT_MODEL = "claude-sonnet-4-5"
_DEFAULT_MAX_TOKENS = 8192
_PROMPT_MAX_CHARS_PER_DOC = 60_000
```

### 9.3 챗봇 "팀장 스타일" 트리거 패턴 (`service/chatbot/chatbot_service.py`)

```python
_LEADER_STYLE_TRIGGERS = (
    "팀장 스타일",
    "팀장님 스타일",
    "팀장스타일",
    "팀장님스타일",
    "팀장 톤",
    "팀장님 톤",
    "팀장 어조",
    "@@팀장",
    "@팀장",
    "leader style",
    "leader's style",
    "approver style",
)
```

`_is_leader_style_request(query)` 가 True이고 응답 `response_type ∈ {"final_edit","edit_document"}` 이면:
- `_fetch_leader_style_hints(document_id)` 호출 → `ApproverPreference.accumulated_data` 에서 추출
- `format_hints = {font: top_fonts[0].name}` (Quill key)
- `pdf_style_hint = {margins:{top,bottom,left,right}, pageSize:{width,height}}`
- 응답 data에 두 키 주입 → 프론트는 `format_hints`를 `quill.formatText`로 즉시 적용, `pdf_style_hint`는 PDF 내보내기 시 활용

---

## 10. 도메인 데이터 모델

13개 테이블. 자세한 컬럼은 `models.py` 참조. 관계 요약:

```
user ──┬─ userteam ─┬─ team
       │            │
       │            └─ document_relation ──── document ─┬─ document_profile (1:1)
       │                                                ├─ document_metadata
       │                                                ├─ recent_document (per user)
       │                                                ├─ trash_document (per user)
       │                                                └─ Document.source_document_id (자기참조)
       │
       ├─ approver_preference (팀장만, 누적 스타일)
       ├─ ban_word, ban_context (팀장만, JSON 리스트)
       ├─ profile_image (1:1)
       └─ chatbot_session ─── chatbot_message
```

**핵심 의미 모델**:
- `Document.status` 라이프사이클: `pending` → (extraction) → `completed` | `ocr_process` | `vector_failed` | `profile_failed` | `failed` → (approve) → `approved`
- `Document.is_delete` + `AllTrashDocument` 이중 표기 — 휴지통 + 작성자별 view
- `DocumentRelation.approver_id` = 그 팀의 팀장 (UserTeam.leader=True)
- `ApproverPreference.accumulated_data` = JSON, `merge_accumulated_data`로 누적

---

## 11. 운영 가시성

### 11.1 Prometheus 메트릭
| 메트릭 | 타입 | 라벨 |
|---|---|---|
| `http_requests_total` | Counter | method, endpoint, status |
| `http_request_duration_seconds` | Histogram | method, endpoint (buckets 12개) |
| `http_active_requests` | Gauge | - |
| `user_requests_total` | Counter | user_id(SHA-256 16자), endpoint |
| `process_cpu_percent` | Gauge | - |
| `process_memory_bytes` / `_mb` | Gauge | - |
| `backend_server` | Info | service, pid |

### 11.2 Redis Stream `stream:api_calls`
- 항목: `{ts, method, path, query, status_code, duration_ms, user_id, client_ip}`
- maxlen=1000 capped
- `/api/v1/admin/recent-calls` 에서 XREVRANGE incremental polling (`since_id`)

### 11.3 운영 환경 정보 (참고)
- 단일 EC2 (EIP `43.203.63.134`)
- KST 00:00 stop / 08:00 start 자동 스케줄
- AWS Budget $50 알람
- AI 서버는 같은 VPC 사설망 가정 — JWT 미부착

---

## 부록 A. 환경변수

```ini
# Web
ENV                                  # local | production
CORS_ORIGINS                         # 콤마 구분
API_V1_STR                           # 기본 "/api/v1"

# JWT
SECRET_KEY
ALGORITHM                            # 기본 HS256
ACCESS_TOKEN_EXPIRE_MINUTES
REFRESH_TOKEN_EXPIRE_MINUTES

# MariaDB (운영)
MARIADB_HOST MARIADB_PORT MARIADB_USERNAME MARIADB_PASSWORD MARIADB_DATABASE

# Redis
REDIS_HOST REDIS_PORT REDIS_PASSWORD REDIS_DB REDIS_SSL

# SMTP
SMTP_SERVER SMTP_PORT MANAGER_EMAIL MANAGER_PASSWORD

# AI/LLM
SERVER_URL                           # show-gy-AI HTTP base
LLAMA_CLOUD_API_KEY                  # 선택 — PDF markdown 추출 향상
ANTHROPIC_API_KEY                    # 요약 reduce 필수 (없으면 503)
GEMINI_API_KEY 또는 GOOGLE_API_KEY    # 요약 map (없으면 fallback)

# 운영
METRICS_ALLOWED_IPS                  # /metrics 화이트리스트 (콤마)
ADMIN_TOKEN                          # /admin/* X-Admin-Token 헤더 비교용
```

---

## 부록 B. 응답 포맷 카탈로그

### 정상 응답 (도메인별)
- 인증: `{status:"success", data:{...}}` 또는 `{status:"success"}`
- 문서 단건: `{status:"success", data:{id, title, file_path, ...}}`
- 요약: `{status:"success", data:{document_id, title}}`
- 팀장 스타일: `{status:"success", has_data:bool, approver_id, data:{...}}`
- 챗봇: `{status, response_type, data, message, title, session_id}`

### 에러 응답 (모두 통일 포맷)
```json
{
  "error_code": "UserNotFound" | "HTTP401" | "UnhandledException" | ...,
  "message": "사용자가 존재하지 않습니다.",
  "path": "/api/v1/user/me"
}
```

---

## 부록 C. 주요 디자인 결정

| 결정 | 이유 |
|---|---|
| **JWT를 HttpOnly Cookie에** | XSS 방어 (JS 토큰 접근 불가) + `withCredentials=true`로 자동 송신 |
| **만료를 401로** | 프론트 axios interceptor 자동 refresh 트리거 조건. 500으로 묶이면 refresh 불가 |
| **IDOR 미통과 시 404 (403 아님)** | 자원 존재 자체를 노출하지 않음 |
| **업로드: partial→fsync→rename** | POSIX atomic. flush 후 크래시로 빈 file_path row가 남지 않음 |
| **휴지통 삭제: 파일 먼저, 한 개라도 실패면 DB 미변경** | 고아 파일/접근 불가 row 동시 방지 |
| **편집 시작 시 매번 복사본** | 동시 편집 회피 (캡스톤 트레이드오프, 의도) |
| **챗봇 실패도 200 + error 포맷** | 프론트 UX 끊김 방지 (대화 흐름 유지) |
| **요약: Map(Gemini, 무료) + Reduce(Claude, 정확)** | 비용 0원 + 품질 균형 |
| **요약: doc_type별 분리 프롬프트** | 양식/논문/회의/공문 추출 의도가 완전 다름 → system_instruction 다르게 |
| **요약: Claude blocks JSON → Delta** | LLM이 Delta ops 직접 생성하면 포맷 오류 잦음 |
| **메트릭 user_id: 서명 검증 후 SHA-256** | 스푸핑 방어 + ID 열거 방어 |
| **CallLog user_id: 서명 미검증** | 모니터링 표시용일 뿐 인증 결정엔 미사용 — 패턴이 다름 |

---

> 📎 출처 파일: `main.py`, `core/{config,security,handlers,exceptions,document_path,profile_path}.py`,
> `api/v1/{api,depends}.py`, `api/v1/endpoints/**/*.py`,
> `service/{user,team,jwt,oauth,document,chatbot,redis}/*.py`,
> `middleware/{prometheus,call_log}_middleware.py`, `models.py`, `schemas/*.py`.
