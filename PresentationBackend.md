# show-gy-backend 발표 자료

> 캡스톤 발표용 백엔드 개요 — 아키텍처 · 엔드포인트 · 보안 · 운영 가치

---

## 1. 한눈에 보는 백엔드

**show-gy-backend**는 사내 문서 작성/검토 협업 플랫폼의 **API 게이트웨이 + 비즈니스 로직 서버**입니다.

- **역할**: 인증, 문서/팀/사용자 관리, 챗봇 라우팅, 스타일 누적, 메트릭 수집
- **포지셔닝**: 프런트엔드(React)와 AI 서비스(`show-gy-AI`) 사이의 **신뢰 경계(trust boundary)** — 외부에서 들어오는 모든 요청을 JWT로 검증하고, 사설망 안의 AI 서버에 권한이 검증된 컨텍스트만 전달
- **상태**: 146 테스트 통과 · MariaDB / SQLite / Redis 연동 · Prometheus 메트릭 노출 · EC2 단일 인스턴스 운영

```
[브라우저(React/Quill)] ──HTTPS──► [show-gy-backend (FastAPI)] ──사설망──► [show-gy-AI (LangGraph)]
                                          │                              
                                          ├── MariaDB (사용자/문서/팀)   
                                          ├── Redis  (JWT 블랙리스트, 챗봇 세션, API 로그 스트림)
                                          ├── 로컬 파일시스템 (문서 저장)
                                          └── Prometheus (/metrics, IP whitelist)
```

---

## 2. 기술 스택

| 영역 | 사용 기술 | 선택 이유 |
|---|---|---|
| Web Framework | **FastAPI 0.121** (async) + **Pydantic v2** | async I/O, 자동 OpenAPI 문서, 타입 안전 |
| ORM | **SQLAlchemy 2.x** + aiomysql / aiosqlite | 운영(MariaDB) ↔ 로컬(SQLite) 동일 코드 |
| 캐시/세션 | **Redis** | JWT 블랙리스트 · 챗봇 대화 메모리 · API 호출 로그 Stream |
| 인증 | **JWT HS256** (HttpOnly Cookie) | XSS 방어 + Refresh Token 분리 |
| PDF 추출 | **PyMuPDF**(고속) + **LlamaParse**(레이아웃) | 텍스트/구조 이원화 추출 |
| 벡터 | **FAISS** + **sentence-transformers** | 임베딩 기반 유사 문서 검색 |
| 메트릭 | **prometheus_client** + custom middleware | 운영 가시성 |
| 메일 | **aiosmtplib** | 비동기 이메일 인증/비번 재발급 |
| LLM 연계 | Anthropic Claude / Groq / Gemini SDK | 요약 파이프라인 (백엔드 → AI 직접 호출 분기) |

---

## 3. 디렉토리 구조

```
show-gy-backend/
├── main.py                  # FastAPI 앱 · 미들웨어 · 예외 핸들러 · /metrics
├── models.py                # SQLAlchemy 모델 13개 (User, Document, Team, Ban*, Chat*, ...)
├── core/                    # 횡단 관심사
│   ├── config.py            # Pydantic Settings (.env 로딩)
│   ├── security.py          # bcrypt, JWT 발급/검증
│   ├── exceptions.py        # BaseCustomException 계층
│   ├── handlers.py          # 단일 포맷 {error_code, message, path}
│   ├── document_path.py     # 파일 저장 경로 + path traversal 방어
│   └── logger.py
├── api/v1/
│   ├── api.py               # 라우터 집계 (/user /auth /chatbot /ban /document /admin)
│   ├── depends.py           # DI 컨테이너 (get_current_user, get_*_service)
│   └── endpoints/
│       ├── admin/           # 관리자 API (recent-calls, routing-snapshot)
│       └── business_router/
│           ├── user/        # auth.py, user.py, ban.py
│           ├── document/    # document_router.py (업로드/평가/편집/승인)
│           └── chatbot/     # call.py (통합/후속/editor/세션/히스토리)
├── service/                 # 비즈니스 로직 (Repository 패턴)
│   ├── user/                # 가입, 로그인, 프로필 이미지
│   ├── team/                # 팀 생성/참여/탈퇴/팀장 권한
│   ├── document/            # 업로드 · 추출 · 요약 · 평가 · 편집 · 승인 · 금칙어
│   ├── chatbot/             # AI 서버 프록시 + 세션/이력 (Redis)
│   ├── jwt/                 # 토큰 발급/갱신/로그아웃 블랙리스트
│   ├── oauth/               # SMTP 이메일 인증 · 비밀번호 재발급
│   └── redis/               # Redis 클라이언트 의존성
├── schemas/                 # Pydantic Request/Response DTO
├── database/                # MariaDB / SQLite async 세션 팩토리
├── middleware/
│   ├── prometheus_middleware.py  # HTTP 메트릭 · 사용자별 트래킹(JWT 검증 후 해시)
│   └── call_log_middleware.py    # Redis Stream에 호출 로그 적재
├── document/  media/  storage/   # 업로드 파일 저장소
└── test/                    # pytest-asyncio (146 passed)
```

---

## 4. 데이터 모델 (핵심 13개 테이블)

| 테이블 | 핵심 컬럼 | 용도 |
|---|---|---|
| `user` | user_id(uniq), hashed_pw, email | 사용자 기본 |
| `team` / `userteam` | team_id, leader(bool) | 팀 + 팀장 구분 |
| `document` | title, file_path, status, extracted_data(JSON), source_document_id | 문서 본문 |
| `document_relation` | document_id, team_id, creator_id, approver_id | 문서-팀-작성자-승인자 매핑 |
| `approver_preference` | approver_id, accumulated_data(JSON), total_approved_count | **팀장 누적 스타일** (승인 시 누적) |
| `document_profile` | profile_data(JSON), version | 평가용 스타일 프로파일 |
| `document_metadata` | meta_data(JSON) | PDF 추출 원본 메타 |
| `ban_word` / `ban_context` | approver_id, ban_*_list(JSON) | 팀장이 정한 금칙어/맥락 |
| `chatbot_session` / `chatbot_message` | thread_id, role, raw_content(JSON) | 챗봇 대화 영속 |
| `trash_document` / `recent_document` | user_id × document_id | 휴지통 · 최근 문서 트래킹 |
| `profile_image` | user_id, profile_file_path | 프로필 사진 |

---

## 5. 서비스 엔드포인트 전수표

### 5-1. 인증/사용자 (`/api/v1/auth`, `/api/v1/user`)
| Method | Path | 설명 |
|---|---|---|
| POST | `/auth/login` | OAuth2PasswordRequestForm 로그인 → JWT 쿠키 발급 |
| POST | `/auth/refresh` | refresh_token 쿠키로 access_token 갱신 |
| POST | `/auth/logout` | 쿠키 제거 + Redis 블랙리스트 등록 |
| POST | `/auth/checking_user_id` | 아이디 중복 확인 |
| POST | `/auth/email` · `/auth/email/verify` | 로그인 사용자 이메일 인증 (코드 발송/검증) |
| POST | `/auth/generate_first_email` · `/auth/first_email` | 비로그인 이메일 인증 (가입/비번 재발급) |
| POST | `/auth/team` | 팀 생성 (팀장 자동 지정) |
| POST | `/auth/team/participation` | 팀 코드로 참여 |
| PATCH | `/auth/team` | 팀장이 멤버 강퇴 |
| DELETE | `/auth/team/{team_code}/quit` | 본인 탈퇴 |
| POST | `/user/` | 회원가입 |
| GET | `/user/me` | 내 정보 |
| PATCH | `/user/me` | 정보 수정 |
| DELETE | `/user/me` | 탈퇴 |
| POST | `/user/re-password` | 비밀번호 재설정 (메일 토큰 검증) |
| POST | `/user/temp_profile` · `/user/profile_image` | 프로필 사진 임시/확정 저장 |
| GET | `/user/profile_image/{path}` | 프로필 사진 조회 |
| GET | `/user/team` | 가입한 팀 목록 |

### 5-2. 문서 (`/api/v1/document`)
| Method | Path | 설명 |
|---|---|---|
| POST | `/document/upload` | **원자성 보장 스트리밍 업로드** (.partial → fsync → os.replace) + 백그라운드 추출 |
| POST | `/document/summarize` | 여러 파일 + 질의 → 요약 Document 자동 생성 (Claude/Gemini 파이프라인) |
| POST | `/document/all` | 사용자가 접근 가능한 전체 문서 목록 |
| POST | `/document/recent` | 최근 열람 문서 (RecentDocument upsert 기반) |
| GET | `/document/trash` · DELETE `/document/trash` | 휴지통 조회/삭제 (Redis 챗봇 이력도 정리) |
| GET | `/document/{id}` | 단건 조회 (IDOR 방어 + Recent 트래킹) |
| GET | `/document/{id}/profile` | 스타일 프로파일 (평가용) |
| GET | `/document/{id}/leader-style` | 팀장 누적 스타일 → 프런트가 Quill/jsPDF에 즉시 적용 |
| GET | `/document/{id}/approved-list` | 같은 팀 승인 문서 목록 (레퍼런스 선택) |
| GET | `/document/{id}/approver-style` | 편집 시작 시 사용할 자연어 스타일 가이드 |
| POST | `/document/{id}/evaluate` | ref/inp profile 묶어 외부 평가 서버에 전달 (placeholder) |
| PATCH | `/document/{id}/start-editing` | **편집 복사본 생성** (동시 편집 회피 설계) |
| PATCH | `/document/{id}/content` | Quill Delta 저장 (creator only) |
| PATCH | `/document/{id}/status` | 편집 종료 / 상태 전환 |
| PATCH | `/document/{id}/trash` · `/document/{id}/restore` | 휴지통 이동/복구 (파일+DB 원자적) |
| POST | `/document/approve/{id}` | **문서 승인 → 팀장 스타일 누적 (ApproverPreference)** |
| GET | `/document/preference/{approver_id}` | 본인 누적 스타일 조회 |

### 5-3. 챗봇 (`/api/v1/chatbot`)
| Method | Path | 설명 |
|---|---|---|
| POST | `/chatbot/call/chatbot/{document_id}` | **통합 엔트리** — action 분기, 스타일/금칙어 자동 주입, AI 서버 호출 |
| POST | `/chatbot/call` | 후속 액션 (주제 선택, 부정문 선택) — 같은 session_id 재사용 |
| POST | `/chatbot/editor` | 드래그 선택 편집 → AI `/chatbot/editor/request` 프록시 |
| GET | `/chatbot/sessions/{doc_id}` | 문서별 세션 목록 |
| GET | `/chatbot/history/{doc_id}?session_id=...` | 세션 대화 내역 (Redis) |

### 5-4. 금칙어 (`/api/v1/ban`)
| Method | Path | 설명 |
|---|---|---|
| POST | `/ban/ban_word_list` | 팀장이 금칙어 리스트 생성 |
| PATCH | `/ban/ban_word/list` | 금칙어 일괄 수정 |
| POST | `/ban/ban_word_list/ban_word` | 금칙어 단건 추가 |

### 5-5. 관리자 (`/api/v1/admin`, ADMIN_TOKEN 헤더 필수)
| Method | Path | 설명 |
|---|---|---|
| GET | `/admin/recent-calls` | Redis Stream에서 최근 API 호출 로그 페이징 조회 |
| GET | `/admin/routing-snapshot` | AI 서버 `describe_model_routing` 프록시 (Claude/Groq/Gemini 라우팅 현황) |

### 5-6. 운영
| Method | Path | 설명 |
|---|---|---|
| GET | `/metrics` | Prometheus scrape (IP whitelist, 내부망 전용) |

---

## 6. 핵심 비즈니스 흐름

### 6-1. 문서 업로드 → 추출 → 평가 → 승인 → 스타일 누적
```
1) /document/upload
   ├─ ALLOWED_EXTENSIONS 검증 (.pdf .docx .xlsx .md .txt)
   ├─ MAX 50MB 스트리밍 (UPLOAD_CHUNK_SIZE=1MB)
   ├─ .partial → fsync → os.replace (atomic, POSIX 보장)
   ├─ DB 트랜잭션 (Document + DocumentRelation 한 번에 commit)
   └─ BackgroundTasks.run_extraction_pipeline (응답 블로킹 X)

2) 추출 (백그라운드)
   ├─ PyMuPDF: 본문 텍스트
   ├─ LlamaParse: 레이아웃/구조
   └─ DocumentProfile, document_metadata 저장

3) /document/{id}/evaluate
   └─ ref_profile + inp_profile → 외부 평가 서버 호출

4) /document/approve/{id} (팀장만)
   └─ ApproverPreference.accumulated_data 병합 (시각 스타일 + 텍스트 스타일)

5) /document/{id}/leader-style
   └─ 누적된 margins/fontFamily/pageSize/tone → 프런트가 Quill/jsPDF에 즉시 적용
```

### 6-2. 챗봇 호출 흐름
```
프런트 ─► /chatbot/call/chatbot/{doc_id}
              │
              ├─ get_approver_id_by_document
              ├─ style_profile / ban_word_list / ban_context 자동 주입
              └─► AI 서버 LangGraph (style_intent_node + ban_check_node 등)
                       │
                       └─► Redis (thread_id = u:USER|d:DOC|s:SESSION)에 대화 영속
```
- 후속 액션(주제/부정문 선택)은 동일 `session_id`로 멀티턴 유지
- 실패 시 200 + `{status:"error", response_type:"exception"}`로 응답 → 프런트 UX 끊김 방지

### 6-3. 요약 파이프라인 (`/document/summarize`)
```
1) 여러 UploadFile + query + doc_types 수신
2) PDF=PyMuPDF, TXT/MD=직독, DOCX=python-docx
3) Groq(70b) 병렬 map — 문서별 1차 요약 (입력 토큰 절감)
4) Claude → 구조화 JSON 요약 (질의 관점 반영)
5) summary_delta_converter → Quill Delta 변환
6) Document row + 디스크에 sidecar JSON 저장
```

---

## 7. 보안 설계 ★

| 위협 | 방어 |
|---|---|
| **IDOR** | `_require_document_access` + `check_document_writer` **2중 체크**, 미인가는 404로 응답(존재 여부 비노출) |
| **JWT 위조** | `jwt.decode(SECRET_KEY, algorithms=[HS256])` — 메트릭 미들웨어도 **서명 검증 후 해시**해서 라벨링 |
| **Path Traversal** | `_validate_safe_name` + `Path.resolve().relative_to(BASE_DIR)` |
| **세션 탈취** | Cookie: `httponly=True`, `samesite=lax`, `secure=ENV=="production"` |
| **로그아웃 우회** | Redis 블랙리스트로 access_token 만료 전 폐기 |
| **/metrics 노출** | `METRICS_ALLOWED_IPS` 내부망 IP 화이트리스트 |
| **관리자 API** | `verify_admin_token` 의존성 + 별도 ADMIN_TOKEN |
| **CORS** | `CORS_ORIGINS` 환경변수 화이트리스트 (운영 시 좁힘) |

---

## 8. 데이터 무결성 (원자성 보장 패턴)

| 케이스 | 패턴 |
|---|---|
| 업로드 | `.partial` → `fsync` → `os.replace` → DB commit (실패 시 파일 unlink) |
| 휴지통 이동 | 파일 move → DB 단일 트랜잭션 (file_path + is_delete + AllTrashDocument) — 실패 시 파일 원위치 |
| 일괄 삭제 | 파일 1개라도 실패 시 DB 미변경 |
| 벡터 인덱스 | `asyncio.Lock` + atomic write + 롤백 |
| 편집 복사 | `start-editing` 매번 복사본 생성 — **의도된 동시 편집 회피 설계** |

---

## 9. 운영 가시성

### 9-1. Prometheus 메트릭
- `http_requests_total{method,endpoint,status}` — 트래픽
- `http_request_duration_seconds` — 응답 시간 히스토그램
- `http_active_requests` — 동시 처리 게이지
- `user_requests_total{user_id_hash,endpoint}` — 유저별 행동 (JWT 검증 후 SHA-256 16자)
- `process_cpu_percent`, `process_memory_mb` — 리소스
- `backend_server` Info — 서비스 메타

### 9-2. CallLogMiddleware
- 모든 호출을 **Redis Stream `stream:api_calls`** 에 적재
- 관리자 `/admin/recent-calls` 에서 incremental polling (`since_id`)으로 실시간 추적

### 9-3. 예외 단일 포맷
- 모든 응답을 `{error_code, message, path}` 로 정규화 → 프런트 토스트/로그 일관성

---

## 10. 환경 변수 (`.env`)
```ini
# DB
MARIADB_HOST  MARIADB_PORT  MARIADB_USERNAME  MARIADB_PASSWORD  MARIADB_DATABASE
# Auth
SECRET_KEY  ALGORITHM  ACCESS_TOKEN_EXPIRE_MINUTES  REFRESH_TOKEN_EXPIRE_MINUTES
# Redis
REDIS_HOST  REDIS_PORT  REDIS_PASSWORD  REDIS_DB  REDIS_SSL
# AI 서버
SERVER_URL
# 외부 LLM/추출
LLAMA_CLOUD_API_KEY  ANTHROPIC_API_KEY
# 메일
SMTP_SERVER  SMTP_PORT  MANAGER_EMAIL  MANAGER_PASSWORD
# 운영
ENV(local|production)  METRICS_ALLOWED_IPS  CORS_ORIGINS
```

---

## 11. 인프라 / 배포

- **단일 EC2** (Elastic IP `43.203.63.134`)
- 비용 최적화: **KST 00:00 stop / 08:00 start** 자동 스케줄
- **AWS Budget $50 알람**
- Docker Compose: 백엔드 + AI + MariaDB + Redis + Prometheus
- AI 서비스는 **사설망 호출** 가정 — JWT 미부착 (백엔드가 게이트웨이 역할)

---

## 12. 테스트

- `pytest-asyncio` + 인메모리 SQLite → 운영 DB 의존 없이 전 영역 커버
- **146 passed**
- 커버리지: IDOR · JWT · 스키마 · 프로파일 · 메트릭 · 추출 · 직렬화

---

## 13. 백엔드의 발표 포인트 (가치 제안)

1. **신뢰 경계 분리** — 모든 권한 검증을 백엔드에서 끝내고, AI 서버는 비즈니스에만 집중
2. **팀장 스타일 자동 누적** — 승인할수록 팀의 문서 스타일이 자동으로 일관화되는 학습 루프
3. **데이터 무결성 우선 설계** — `.partial → fsync → atomic rename` 등 production-grade 패턴
4. **운영 가시성 내장** — Prometheus + Redis Stream으로 별도 APM 없이도 트래픽/유저 행동 추적
5. **확장 가능한 라우터 구조** — `business_router` / `admin` 분리, 새 도메인 추가 비용 낮음
6. **다중 LLM 라우팅 대응** — Claude(요약) · Groq(map) · Gemini(보조) 각각 직접 호출 가능한 어댑터 보유
7. **테스트 자동화** — 인메모리 SQLite로 CI 비용 최소화, 146 케이스가 회귀 방어망 역할

---

> 📎 **출처 파일**: `main.py`, `api/v1/*`, `service/*`, `models.py`, `core/config.py`, `middleware/*`, `BACKEND.md`
