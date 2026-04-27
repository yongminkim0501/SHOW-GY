# show-gy-backend 현황

> 최종 업데이트: 2026-04-15 | 브랜치: `temp/0412`

## 기술 스택
- FastAPI (async) + Pydantic v2
- SQLAlchemy 2.x — SQLite(로컬) / MariaDB(운영, async via aiomysql)
- Redis — JWT 블랙리스트, 챗봇 세션 대화 저장
- PyMuPDF + LlamaParse (PDF 추출)
- FAISS + sentence-transformers (벡터 검색)
- Prometheus client (메트릭)
- JWT HS256 (쿠키 기반 인증)

## 주요 엔드포인트

### 인증
| Method | Path | 설명 |
|---|---|---|
| POST | `/api/v1/auth/login` | 로그인 (JWT 쿠키) |
| POST | `/api/v1/auth/refresh` | access_token 갱신 |
| POST | `/api/v1/auth/logout` | 로그아웃 |
| POST | `/api/v1/user/` | 회원가입 |
| GET | `/api/v1/user/me` | 현재 사용자 정보 |

### 문서
| Method | Path | 설명 |
|---|---|---|
| POST | `/api/v1/document/upload` | 문서 업로드 (스트리밍, atomic) |
| POST | `/api/v1/document/all` | 전체 문서 목록 |
| GET | `/api/v1/document/{id}` | 단일 문서 (IDOR 방어) |
| GET | `/api/v1/document/{id}/profile` | DocumentProfile 조회 |
| GET | `/api/v1/document/{id}/leader-style` | 팀장 누적 스타일 |
| GET | `/api/v1/document/{id}/approved-list` | 팀 승인 문서 목록 |
| POST | `/api/v1/document/{id}/evaluate` | 평가 (placeholder) |
| PATCH | `/api/v1/document/{id}/content` | Delta 저장 (creator only) |
| PATCH | `/api/v1/document/{id}/start-editing` | 편집 복사본 생성 |
| POST | `/api/v1/document/approve/{id}` | 문서 승인 + 스타일 누적 |

### 챗봇
| Method | Path | 설명 |
|---|---|---|
| POST | `/api/v1/chatbot/call/chatbot/{doc_id}` | 통합 챗봇 호출 |
| POST | `/api/v1/chatbot/call` | 후속 액션 |
| POST | `/api/v1/chatbot/editor` | 드래그 선택 편집 |
| GET | `/api/v1/chatbot/sessions/{doc_id}` | 세션 목록 |
| GET | `/api/v1/chatbot/history/{doc_id}` | 대화 내역 (Redis) |

### 모니터링
| Method | Path | 설명 |
|---|---|---|
| GET | `/metrics` | Prometheus (IP whitelist) |

## 보안
- IDOR 방어: `_require_document_access` + `check_document_writer` 2중 체크
- JWT 서명 검증: `jwt.decode(SECRET_KEY, algorithms=[HS256])`
- Path traversal: `_validate_safe_name` + `resolve().relative_to(BASE_DIR)`
- 쿠키: `secure=ENV=="production"`, `httponly=True`, `samesite=lax`

## 스토리지
- 업로드: `.partial` → `fsync` → `os.replace` (atomic)
- 휴지통: UUID prefix로 충돌 방지
- 일괄 삭제: 파일 실패 시 DB 미변경
- 벡터: `asyncio.Lock` + atomic write + 롤백

## 테스트
- **146 passed** (pytest-asyncio, 인메모리 SQLite)
- 커버리지: IDOR, JWT, schema, profile, metrics, extraction, serialization

## 환경변수 (.env)
```
MARIADB_HOST, MARIADB_PORT, MARIADB_USERNAME, MARIADB_PASSWORD, MARIADB_DATABASE
SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_MINUTES
REDIS_HOST, REDIS_PORT, REDIS_PASSWORD, REDIS_DB, REDIS_SSL
SERVER_URL (AI 서버), LLAMA_CLOUD_API_KEY
SMTP_SERVER, SMTP_PORT, MANAGER_EMAIL, MANAGER_PASSWORD
ENV (local/production), METRICS_ALLOWED_IPS
```
