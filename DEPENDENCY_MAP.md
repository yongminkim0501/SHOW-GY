# show-gy-backend 의존성 맵

> 라우터 → Depends 체인 → Service → Repository → 인프라까지의 전체 연결 관계.
> Mermaid 다이어그램은 GitHub/VSCode/`obsidian` 등 대부분의 마크다운 뷰어에서 자동 렌더링됩니다.

---

## 0. DI 패턴 한눈에 보기

이 백엔드는 **`api/v1/depends.py`를 단일 DI 컨테이너**로 사용합니다.
모든 객체는 FastAPI `Depends()` 체인을 따라 요청 단위로 생성됩니다.

```
[라우터 엔드포인트]
   └─ Depends(get_*_service)         ─┐
        └─ Depends(get_*_repo)        │  api/v1/depends.py
             └─ Depends(get_db | get_redis)
                  └─ AsyncSession | Redis (싱글톤)
```

- **Service 계층**: 비즈니스 로직, Repository만 의존
- **Repository 계층**: ORM/Redis 직접 접근, AsyncSession 또는 Redis만 의존
- **인프라**: `get_db` (MariaDB/SQLite), `redis_client` (싱글톤), `MailSender` (SMTP)

---

## 1. 디렉토리/모듈 의존성 (전체 조망)

화살표 = "import 한다" (A → B 는 A가 B에 의존).

```mermaid
graph LR
    subgraph Entry
        MAIN[main.py]
    end

    subgraph API
        APIV1[api/v1/api.py]
        DEP[api/v1/depends.py]
        EP_USER[endpoints/user/*]
        EP_DOC[endpoints/document/*]
        EP_CHAT[endpoints/chatbot/*]
        EP_ADMIN[endpoints/admin/*]
    end

    subgraph Service
        SVC_USER[service/user]
        SVC_TEAM[service/team]
        SVC_DOC[service/document]
        SVC_CHAT[service/chatbot]
        SVC_JWT[service/jwt]
        SVC_OAUTH[service/oauth]
        SVC_REDIS[service/redis]
    end

    subgraph Core
        CFG[core/config]
        SEC[core/security]
        EXC[core/exceptions]
        HDL[core/handlers]
        DPATH[core/document_path]
        PPATH[core/profile_path]
        LOG[core/logger]
    end

    subgraph Infra
        DB[database/*]
        MID_PROM[middleware/prometheus]
        MID_LOG[middleware/call_log]
        MODELS[models.py]
        SCHEMAS[schemas/*]
    end

    MAIN --> APIV1
    MAIN --> CFG
    MAIN --> HDL
    MAIN --> MID_PROM
    MAIN --> MID_LOG
    MAIN --> EXC

    APIV1 --> EP_USER
    APIV1 --> EP_DOC
    APIV1 --> EP_CHAT
    APIV1 --> EP_ADMIN

    EP_USER --> DEP
    EP_DOC --> DEP
    EP_CHAT --> DEP
    EP_ADMIN --> DEP

    EP_USER --> SCHEMAS
    EP_DOC --> SCHEMAS
    EP_DOC --> DPATH
    EP_DOC --> MODELS
    EP_CHAT --> SCHEMAS
    EP_CHAT --> MODELS

    DEP --> SVC_USER
    DEP --> SVC_TEAM
    DEP --> SVC_DOC
    DEP --> SVC_CHAT
    DEP --> SVC_JWT
    DEP --> SVC_OAUTH
    DEP --> SVC_REDIS
    DEP --> DB

    SVC_USER --> MODELS
    SVC_USER --> SCHEMAS
    SVC_USER --> SEC
    SVC_USER --> EXC
    SVC_USER --> PPATH

    SVC_TEAM --> MODELS
    SVC_TEAM --> SCHEMAS
    SVC_TEAM --> SEC
    SVC_TEAM --> DPATH

    SVC_DOC --> MODELS
    SVC_DOC --> SCHEMAS
    SVC_DOC --> DPATH
    SVC_DOC --> EXC
    SVC_DOC --> CFG

    SVC_CHAT --> MODELS
    SVC_CHAT --> SCHEMAS
    SVC_CHAT --> SVC_DOC
    SVC_CHAT --> CFG

    SVC_JWT --> SVC_USER
    SVC_JWT --> SEC
    SVC_JWT --> EXC

    SVC_OAUTH --> CFG
    SVC_OAUTH --> EXC
    SVC_OAUTH --> SCHEMAS

    SVC_REDIS --> CFG
    SVC_REDIS --> EXC

    MID_PROM --> CFG
    MID_LOG --> SVC_REDIS

    CFG -.->|env| ENV[(.env)]
    DB -.-> CFG
```

**관찰 포인트**
- 순환 의존성 없음 (단방향 — entry → api → service → core/infra)
- `service/chatbot`이 `service/document`에 의존 (DocumentService 주입)
- `service/jwt`가 `service/user`에 의존 (UserCRUD 주입)
- `middleware/call_log` → `service/redis/redis_dependency` (싱글톤 `redis_client` 참조)

---

## 2. DI 체인 그래프 (`api/v1/depends.py`)

이 파일이 백엔드의 **DI 컨테이너 단일 진실 공급원**입니다. 모든 함수가 여기에 모여 있습니다.

```mermaid
graph TD
    DB[(AsyncSession<br/>get_db)]:::infra
    RC_RAW[(Redis raw<br/>redis_client 싱글톤)]:::infra
    SMTP[(SMTP<br/>MailSender)]:::infra
    COOKIE[/access_token Cookie/]:::input
    HDR[/X-Admin-Token Header/]:::input

    DB --> get_user_crud --> UC[UserCRUD]
    DB --> get_team_crud --> TC[TeamCRUD]
    DB --> get_ban_repo --> BR[BanRepository]
    DB --> get_document_repo --> DR[DocumentRepository]
    DB --> get_chatbot_repo --> CR[ChatbotRepository]

    RC_RAW --> get_redis --> get_redis_client --> RClient[RedisClient]
    RClient --> get_jwt_repository --> JR[JwtRepository]
    RClient --> get_mail_crud --> MC[MailCRUD]

    SMTP --> get_mail_sender --> MS[MailSender]

    UC --> get_user_service
    JR --> get_user_service
    get_user_service --> US[UserService]

    UC --> get_not_login_user_service --> USNL[UserService<br/>no jwt]

    UC --> get_JwtAuthService
    JR --> get_JwtAuthService
    get_JwtAuthService --> JAS[JwtAuthService]

    COOKIE --> get_current_user
    JAS --> get_current_user
    get_current_user --> USER((User))

    TC --> get_team_service --> TS[TeamService]
    BR --> get_ban_service --> BS[BanService]
    DR --> get_document_service --> DS[DocumentService]

    CR --> get_chatbot_service
    DS --> get_chatbot_service
    RClient --> get_chatbot_service
    get_chatbot_service --> CS[ChatBotService]

    MC --> get_not_login_mail_service
    MS --> get_not_login_mail_service
    get_not_login_mail_service --> MSVC_NL[MailService<br/>no user]

    UC --> get_mail_service
    MC --> get_mail_service
    MS --> get_mail_service
    get_mail_service --> MSVC[MailService]

    HDR --> verify_admin_token

    classDef infra fill:#fce4d8,stroke:#a44
    classDef input fill:#e1f0ff,stroke:#36c
```

**읽는 법**: 화살표를 따라가면 그 객체가 생성될 때 어떤 의존이 필요한지 알 수 있습니다.
예: `ChatBotService`는 `ChatbotRepository(←DB)` + `DocumentService(←DocumentRepository←DB)` + `RedisClient(←Redis)` 3개에 동시에 의존.

---

## 3. Service / Repository 클래스 의존성

생성자 시그니처로부터 추출.

```mermaid
classDiagram
    direction LR

    class UserService {
        +crud: UserCRUD
        +token_repository: JwtRepository?
    }
    class UserCRUD { +db: AsyncSession }

    class TeamService { +crud: TeamCRUD }
    class TeamCRUD { +db: AsyncSession }

    class DocumentService { +repo: DocumentRepository }
    class DocumentRepository { +db: AsyncSession }

    class ChatBotService {
        +repo: ChatbotRepository
        +document_service: DocumentService
        +redis_client: RedisClient
    }
    class ChatbotRepository { +db: AsyncSession }

    class BanService { +ban_repo: BanRepository }
    class BanRepository { +db: AsyncSession }

    class JwtAuthService {
        +user_crud: UserCRUD
        +jwt_redis: JwtRepository
    }
    class JwtRepository { +redis_client: RedisClient }

    class MailService {
        +mail_crud: MailCRUD
        +sender: MailSender
        +user_crud: UserCRUD?
    }
    class MailCRUD { +redis: RedisClient }
    class MailSender { }
    class RedisClient { +redis_client: Redis }

    UserService --> UserCRUD
    UserService --> JwtRepository
    TeamService --> TeamCRUD
    DocumentService --> DocumentRepository
    ChatBotService --> ChatbotRepository
    ChatBotService --> DocumentService
    ChatBotService --> RedisClient
    BanService --> BanRepository
    JwtAuthService --> UserCRUD
    JwtAuthService --> JwtRepository
    JwtRepository --> RedisClient
    MailService --> MailCRUD
    MailService --> MailSender
    MailService --> UserCRUD
    MailCRUD --> RedisClient
```

**가장 의존이 많은 객체**: `ChatBotService` (3개) > `MailService`(3개) > `JwtAuthService`(2개) > `UserService`(2개).
**리프 객체**: `MailSender`, `RedisClient`, `UserCRUD/TeamCRUD/DocumentRepository/ChatbotRepository/BanRepository/JwtRepository`.

---

## 4. 라우터 → Depends 매트릭스

각 엔드포인트가 호출 시 어떤 객체를 주입받는지.

### 4-1. `endpoints/business_router/user/auth.py`
| 엔드포인트 | get_current_user | get_user_service | get_not_login_user_service | get_JwtAuthService | get_mail_service | get_not_login_mail_service | get_team_service |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| POST `/auth/checking_user_id` | | | ● | | | | |
| POST `/auth/login` | | ● | | | | | |
| POST `/auth/refresh` | | | | ● | | | |
| POST `/auth/logout` | | | | ● | | | |
| POST `/auth/email` · `/auth/email/verify` | | | | | ● | | |
| POST `/auth/generate_first_email` · `/auth/first_email` | | | | | | ● | |
| POST `/auth/team` · `/auth/team/participation` | ● | | | | | | ● |
| PATCH `/auth/team` · DELETE `/auth/team/{code}/quit` | ● | | | | | | ● |

### 4-2. `endpoints/business_router/user/user.py`
| 엔드포인트 | get_current_user | get_user_service | get_team_service | get_mail_crud |
|---|:---:|:---:|:---:|:---:|
| GET `/user/me` | ● | ● | | |
| POST `/user/` (회원가입) | | ● | | |
| PATCH `/user/me` · DELETE `/user/me` | ● | ● | | |
| POST `/user/re-password` | | ● | | ● |
| POST `/user/temp_profile` · `/user/profile_image` | ● | ● | | |
| GET `/user/profile_image/{path}` | ● | ● | | |
| GET `/user/team` | ● | | ● | |

### 4-3. `endpoints/business_router/user/ban.py`
| 엔드포인트 | get_current_user | get_ban_service |
|---|:---:|:---:|
| POST `/ban/ban_word_list` | ● | ● |
| PATCH `/ban/ban_word/list` | ● | ● |
| POST `/ban/ban_word_list/ban_word` | ● | ● |

### 4-4. `endpoints/business_router/document/document_router.py`
| 엔드포인트 | get_current_user | get_document_service | get_team_service | get_chatbot_service | get_db |
|---|:---:|:---:|:---:|:---:|:---:|
| POST `/document/all` · `/document/recent` | ● | ● | | | |
| GET `/document/trash` | ● | ● | | | |
| DELETE `/document/trash` | ● | ● | | ● | |
| GET `/document/{id}` | ● | ● | | | ● |
| GET `/document/{id}/profile` · `/leader-style` · `/approved-list` · `/approver-style` | ● | ● | | | (일부) |
| POST `/document/{id}/evaluate` | ● | ● | | | |
| POST `/document/upload` | ● | | ● | | ● |
| POST `/document/summarize` | ● | | ● | | ● |
| POST `/document/approve/{id}` | ● | | | | ● |
| GET `/document/preference/{approver_id}` | ● | | | | ● |
| PATCH `/document/{id}/trash` · `/restore` | ● | ● | | | |
| PATCH `/document/{id}/start-editing` · `/content` · `/status` | ● | ● | | | (일부) |

### 4-5. `endpoints/business_router/chatbot/call.py`
| 엔드포인트 | get_current_user | get_chatbot_service | get_document_service | get_ban_repo |
|---|:---:|:---:|:---:|:---:|
| POST `/chatbot/call/chatbot/{doc_id}` | ● | ● | ● | ● |
| POST `/chatbot/call` (후속) | ● | ● | | |
| POST `/chatbot/editor` | ● | ● | | |
| GET `/chatbot/sessions/{doc_id}` · `/history/{doc_id}` | ● | ● | | |

### 4-6. `endpoints/admin/admin_router.py`
| 엔드포인트 | verify_admin_token | 외부 의존 |
|---|:---:|---|
| GET `/admin/recent-calls` | ● | Redis Stream `stream:api_calls` |
| GET `/admin/routing-snapshot` | ● | httpx → AI 서버 `/admin/routing-snapshot` |

---

## 5. 인프라/외부 시스템 의존성

```mermaid
graph LR
    subgraph Backend
        SVC[Service Layer]
        REPO[Repository Layer]
        MW[Middleware]
    end

    subgraph 인프라
        DB[(MariaDB / SQLite)]
        REDIS[(Redis)]
        DISK[로컬 디스크<br/>document/ media/]
    end

    subgraph 외부
        AI[show-gy-AI<br/>HTTP]
        SMTP[Gmail SMTP]
        EVAL[평가 서버<br/>placeholder]
    end

    REPO -->|aiomysql/aiosqlite| DB
    REPO -->|JWT 블랙리스트<br/>챗봇 세션<br/>메일 코드| REDIS
    SVC -->|파일 atomic write<br/>profile image| DISK
    SVC -.->|httpx 프록시| AI
    SVC -->|aiosmtplib| SMTP
    SVC -.->|evaluate 엔드포인트| EVAL
    MW -->|stream:api_calls<br/>XADD| REDIS
    MW -->|http_*_total<br/>Counter/Histogram/Gauge| PROM[(Prometheus<br/>/metrics)]
```

| 외부 의존 | 호출 지점 | 비고 |
|---|---|---|
| MariaDB | `database/mariadb_session.py` → 모든 *Repository | 운영 |
| SQLite | `database/local_develop_session.py` → 모든 *Repository | 로컬/테스트 |
| Redis | `service/redis/redis_dependency.py:redis_client` 싱글톤 | JWT 블랙리스트 / 챗봇 세션 / 메일 코드 / API 호출 로그 Stream |
| Gmail SMTP | `service/oauth/email_sender_service.py:MailSender` | aiosmtplib |
| show-gy-AI | `service/chatbot/chatbot_service.py` (httpx) | 사설망 가정, JWT 미부착 |
| 평가 서버 | `endpoints/document_router.py:evaluate_document` | placeholder, VPN URL 미정 |
| Prometheus | `middleware/prometheus_middleware.py` | `/metrics` 엔드포인트 |

---

## 6. 함수 호출 체인 (대표 흐름 3개)

### 6-1. 로그인
```
auth.login_user
  └─ UserService.login_user(response, user_id, user_pw)
       ├─ UserCRUD.get_user_by_id_for_password_check
       ├─ core.security.verify_password
       ├─ core.security.create_jwt_token (access + refresh)
       └─ response.set_cookie ×2  (httponly, samesite=lax)
```

### 6-2. 문서 업로드
```
document_router.upload_document
  ├─ TeamService.get_team_code_by_team_name
  │    └─ TeamCRUD.get_team_by_name
  ├─ TeamService.get_leader_id_by_team_code
  │    └─ TeamCRUD.get_leader_by_team_id
  ├─ core.document_path.get_user_draft_upload_path
  ├─ open(partial) → fsync → os.replace        (atomic)
  ├─ db.add(Document) → db.add(DocumentRelation) → db.commit  (단일 TX)
  ├─ BackgroundTasks.add_task(run_extraction_pipeline)
  └─ _touch_recent_document (RecentDocument upsert)
```

### 6-3. 챗봇 통합 호출
```
chatbot.call_chatbot_unified
  ├─ DocumentService.repo.get_approver_id_by_document
  ├─ DocumentService.get_style_profile_by_document
  │    ├─ DocumentRepository.get_approver_id_by_document
  │    ├─ DocumentRepository.get_approver_preference
  │    └─ preference_service.format_style_profile
  ├─ BanRepository.get_ban_word_list / get_ban_context
  └─ ChatBotService.request_llm
       ├─ httpx → show-gy-AI /api/v1/chatbot/request
       └─ ChatbotRepository.save_message / RedisClient.append_history
```

---

## 7. 첫 업로드(요약) 파이프라인 — 멀티 파일 + 채팅창 query

`POST /api/v1/document/summarize` 엔드포인트 한 방으로, **여러 파일 + 채팅창 질의문 + 파일별 doc_type** 을 받아 한 편의 결과 Document를 생성합니다. 이 흐름은 `/upload`(단일 파일 + 백그라운드 추출)와 완전히 분리된 별도 파이프라인입니다.

### 7-1. 요청 입력 (multipart/form-data)
| 필드 | 타입 | 설명 |
|---|---|---|
| `files` | `list[UploadFile]` | 1개 이상의 파일 (.pdf .docx .txt .md, 50MB/파일) |
| `query` | `str` | **채팅창에서 입력한 질의문** (요약 관점) |
| `team_name` | `str` | 팀명 (개인용은 `personal`) |
| `doc_types` | `list[str]` | `files`와 같은 순서로 각 파일 유형 지정 — `template` / `paper` / `meeting` / `official_report` / `general`. 비거나 짧으면 부족분은 `general`로 자동 보정 |

→ 프론트는 응답의 `document_id`로 `/summary/center/{id}` 페이지로 이동.

### 7-2. 전체 단계 (5 stages)

```
[엔드포인트]    document_router.summarize_documents
                  │
                  ▼
[Stage 1] save_uploaded_files
            partial → fsync → os.replace (파일별 atomic)
            실패 시 부분 저장 파일 전부 unlink
                  │
                  ▼
[Stage 2] build_documents_payload
            ext별 inline 추출
              .pdf → PyMuPDF (fitz)
              .txt .md → 직독
              .docx → 빈 문자열 (확장 여지)
            _PER_DOC_TEXT_LIMIT=200,000자 트런케이트
                  │
                  ▼
[Stage 2.5] gemini_summarizer.map_summarize  ★ doc_type별 프롬프트 분기
            asyncio.Semaphore(3) 병렬, 문서당 _MAX_TEXT_CHARS=25,000자
            doc_type별 SYSTEM_PROMPT → Gemini 2.5 Flash
            결과 통일 dict: {filename, doc_type, sections:[{heading,content}], is_template}
            실패/파싱오류 → general fallback (raw 단일 섹션)
                  │
                  ▼
[Stage 3] SummarizeService.summarize  ★ Claude reduce
            payload + query → Anthropic SDK (claude-sonnet-4-5)
            SYSTEM_PROMPT의 [모드 결정]으로 양식 모드 / 일반 모드 자동 선택
            응답: {title, blocks:[heading|paragraph|bullet_list|ordered_list|table|blockquote|divider]}
                  │
                  ▼
[Stage 4] summary_json_to_delta
            blocks JSON → Quill Delta ops 배열
                  │
                  ▼
[Stage 5] _save_delta_sidecar + DB commit
            summary_<uuid>.json 디스크 저장
            Document(extension="json", status="completed", extracted_data={delta_document}) +
            DocumentRelation 단일 트랜잭션 commit
            실패 시 sidecar unlink + db.rollback (원본 업로드 파일은 사용자 자료라 유지)
                  │
                  ▼
[응답]   {status, data:{document_id, title}}
[프론트] _touch_recent_document → /summary/center/{id} 이동
```

### 7-3. doc_type별 프롬프트 분기 (Map 단계)

`service/document/gemini_summarizer.py:_PROMPTS` 딕셔너리에서 **doc_type별로 system_instruction을 다르게** 주입해 Gemini를 호출합니다. 출력 JSON 스키마도 타입마다 다릅니다.

| doc_type | 추출 의도 | Gemini 출력 스키마 | 정규화 후 sections |
|---|---|---|---|
| **`template`** | 양식의 **헤더 골격만** (사용자가 채울 구조) | `{doc_type:"template", section_headers:["1. 제목","2. 개요", ...]}` | `[{heading:"...", content:""}]`, `is_template=True` |
| **`paper`** | 논문 자연 섹션 (Abstract/Method/Results/Conclusion 등 5~8개) | `{doc_type:"paper", sections:[{heading,content}]}` | 그대로, content는 3~7문장 |
| **`meeting`** | 회의록 **고정 5개 헤더** (일시·참석자/안건/논의/결정/향후) | `{doc_type:"meeting", sections:[...5개 고정]}` | 그대로, 누락 시 `"(원문에 명시되지 않음)"` |
| **`official_report`** | 공문·보고서 **고정 4개 헤더** (제목·발신/개요/본문/결론·요청) | `{doc_type:"official_report", sections:[...4개 고정]}` | 그대로 |
| **`general`** | 자유 요약 (분량 원본의 1/5~1/10) | `{doc_type:"general", summary:"..."}` | `[{heading:"요약", content:summary}]` |

#### 프롬프트 핵심 규칙 (공통)
- **출력은 유효한 JSON 객체 하나만** — 코드펜스/설명/주석 금지, 첫 문자 `{`, 마지막 `}`
- **원문에 없는 사실 절대 생성 금지** (숫자/모델명/저자명/날짜 원문 보존)
- **빈 칸/플레이스홀더 제외** (`___`, `(   )`, `{날짜}`, `○○○`)
- **예시 도메인 콘텐츠 제거** (양식이 "ML/DL/GPT 비교"를 예시로 보여줘도 실제 입력이 다르면 흔적까지 모두 삭제)
- **메타·채점 섹션 제외** (평가 기준/배점/제출 안내/마감일/파일명 규칙)

#### Gemini 호출 설정
| 항목 | 값 |
|---|---|
| 모델 | `gemini-2.5-flash` (`_GEMINI_MODEL`) |
| temperature | 0.2 |
| max_output_tokens | 8192 |
| response_mime_type | `application/json` |
| 타임아웃 | 60s (`_GEMINI_TIMEOUT_SEC`) |
| 동시성 | 3 (`asyncio.Semaphore(_GEMINI_CONCURRENCY)`) |
| 재시도 | 1회 (429/ResourceExhausted/503만, 6초 backoff) |
| API 키 | `GEMINI_API_KEY` 또는 `GOOGLE_API_KEY` (둘 다 없으면 map 단계 스킵 → 원본 단일 섹션) |

### 7-4. Claude Reduce 단계 (`summarize_service.py`)

Gemini가 만든 sections 묶음 + 채팅창 query → Claude가 **한 편의 최종 결과 문서**로 종합.

#### SYSTEM_PROMPT 핵심 — 두 가지 모드 자동 결정

| 모드 | 트리거 | 동작 |
|---|---|---|
| **양식 모드** | 입력에 `is_template=True` 문서가 **1개 이상** 있을 때 | 양식 sections 헤더를 결과의 **골격으로 사용**, 다른 문서들의 sections content를 헤딩 의미 유사도로 매핑. 예시 도메인/메타·채점 섹션은 모두 제거. 도메인 색채(예: "Week N 과제", "○○학과") 일반화. |
| **일반 모드** | 양식 문서가 없을 때 | H1 제목 + "핵심 요약 (TL;DR)" H2 (3~5개 bullets) + H2/H3 본문 분할. 여러 문서면 비교/대조 table 1개 이상 적극 생성. |

#### Claude 출력 스키마 (`blocks`)
```json
{
  "title": "결과 문서 제목",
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
```

#### Claude 호출 설정
| 항목 | 값 |
|---|---|
| 모델 | `claude-sonnet-4-5` (`_DEFAULT_MODEL`) |
| max_tokens | 8192 |
| 문서당 최대 컨텍스트 | 60,000자 (`_PROMPT_MAX_CHARS_PER_DOC`) |
| 호출 방식 | sync (Anthropic SDK가 sync) — async 라우터 안에서 직접 호출 |
| API 키 | `ANTHROPIC_API_KEY` (없으면 503) |

#### user message 조립 (`_build_user_message`)
```
[사용자 질의]
{query}

[첨부된 문서 수] N (그중 doc_type=template 문서 K개)

===== 문서 1 (doc_type=paper): paper.pdf =====
  [1] Abstract
      ...
  [2] Method
      ...

===== 문서 2 (doc_type=template) [양식 — heading 골격만 사용, content는 비어있음]: form.pdf =====
  [1] 1. 제목
  [2] 2. 본론
  ...

위 입력을 보고 SYSTEM_PROMPT의 [모드 결정] 규칙대로 양식 모드 / 일반 모드를 선택해
최종 결과 문서를 JSON으로 출력하세요.
```

### 7-5. 의존성/호출 체인

```mermaid
graph TD
    EP[document_router.summarize_documents]:::router
    TS[TeamService.get_team_code_by_team_name<br/>get_leader_id_by_team_code]:::svc
    RUN[run_summarize_pipeline]:::pipe

    SAVE[save_uploaded_files]:::pipe
    BUILD[build_documents_payload]:::pipe
    EXT_PDF[_extract_text_from_pdf<br/>PyMuPDF fitz]:::infra
    EXT_PLAIN[_extract_text_from_plain]:::infra

    MAP[map_summarize<br/>asyncio.Semaphore=3]:::pipe
    PROC[_process_one × N]:::pipe
    PROMPTS{{_PROMPTS[doc_type]<br/>template/paper/meeting/<br/>official_report/general}}:::prompt
    GEMINI[(Gemini 2.5 Flash<br/>generate_content_async)]:::ext
    NORM[_normalize_to_sections<br/>fallback→general]:::pipe

    SS[SummarizeService.summarize]:::svc
    BUM[_build_user_message]:::pipe
    SYS{{SYSTEM_PROMPT<br/>양식 모드 / 일반 모드 자동 결정}}:::prompt
    CLAUDE[(Claude sonnet-4-5<br/>messages.create)]:::ext
    PARSE[_extract_json_object]:::pipe

    CONV[summary_json_to_delta]:::pipe
    SIDECAR[_save_delta_sidecar<br/>summary_uuid.json]:::infra
    DB[(Document + DocumentRelation<br/>db.commit)]:::infra
    TOUCH[_touch_recent_document]:::pipe

    EP --> TS
    EP --> RUN
    RUN --> SAVE
    SAVE --> BUILD
    BUILD --> EXT_PDF
    BUILD --> EXT_PLAIN
    BUILD --> MAP
    MAP --> PROC
    PROC --> PROMPTS
    PROC --> GEMINI
    PROC --> NORM
    NORM --> SS
    SS --> BUM
    BUM --> SYS
    SS --> CLAUDE
    CLAUDE --> PARSE
    PARSE --> CONV
    CONV --> SIDECAR
    CONV --> DB
    DB --> TOUCH

    classDef router fill:#e1f0ff,stroke:#36c
    classDef svc fill:#f0f0ff,stroke:#66c
    classDef pipe fill:#f5f5f5,stroke:#888
    classDef infra fill:#fce4d8,stroke:#a44
    classDef ext fill:#e8ffe8,stroke:#393
    classDef prompt fill:#fff8d0,stroke:#aa3
```

### 7-6. 실패/fallback 매트릭스

| 단계 | 실패 원인 | 동작 |
|---|---|---|
| save_uploaded_files | 파일 형식/크기 위반 | 부분 저장된 파일 전부 unlink → `ValueError` (400) |
| _extract_text | PyMuPDF 미설치 / PDF 깨짐 | 빈 문자열 반환, 전체 payload가 빈 텍스트면 `ValueError` |
| map_summarize | GEMINI_API_KEY 없음 | map 스킵 → 원본 단일 섹션 (`{heading:"본문", content:raw}`)으로 통과 |
| _process_one | 429/503/ResourceExhausted | 6초 backoff 후 1회 재시도, 그래도 실패면 general fallback |
| _process_one | JSON 파싱 실패 | general fallback (원본 raw 텍스트) |
| SummarizeService | ANTHROPIC_API_KEY 없음 | `RuntimeError` → 503 |
| SummarizeService | Anthropic APIError | 로그 + raise → 500 |
| _extract_json_object | 코드펜스/잡설 포함 | 정규식으로 코드펜스 제거 → 첫 `{` ~ 마지막 `}` 추출 시도 |
| _save_delta_sidecar / db.commit | 디스크/DB 오류 | sidecar unlink + db.rollback (원본 업로드 파일은 유지) |

→ 한 문서가 실패해도 **나머지 문서로 진행**되고, 전체가 실패해도 사용자 원본은 안전.

### 7-7. 채팅창 query의 역할 (2회 사용됨)

```
사용자 채팅창 query
  │
  ├─► Stage 2.5 Gemini map
  │     user_msg = "[사용자 질의]\n{query}\n\n[파일명]\n{filename}\n\n[파일 내용]\n{text}"
  │     → doc_type별 프롬프트가 query 관련 내용을 우선해 sections 추출
  │
  └─► Stage 3 Claude reduce
        user_message = "[사용자 질의]\n{query}\n\n[첨부 문서 수] ...\n===== 문서 1 ===== ..."
        → SYSTEM_PROMPT의 [공통 톤/내용 규칙]: "사용자 질의에 정확히 답하는 방향으로 구성. 무관한 내용은 생략."
```

→ Map과 Reduce 두 단계 모두 query를 컨텍스트로 받아, "양식만 줬는데 LLM 논문 2편으로 채워달라" 같은 도메인 변환도 가능. query가 비어있으면 `"첨부된 문서들의 전반 핵심을 종합 요약해주세요."`로 기본화.

### 7-8. 디자인 결정 (왜 이렇게?)

| 결정 | 이유 |
|---|---|
| **Map = Gemini, Reduce = Claude** | Gemini 무료 한도 + 빠른 응답으로 N개 문서 병렬 추출, Claude는 종합/포맷팅에 정확도가 더 좋음 → 비용 0원, 품질 유지 |
| **doc_type별 프롬프트 분리** | 양식(헤더만) / 논문(자연 섹션) / 회의(고정 5) / 공문(고정 4) / 일반(자유)은 추출 의도가 완전히 다름. system_instruction을 타입별로 다르게 주입해 LLM이 각 도메인 규약을 정확히 따르도록 |
| **양식 vs 일반 모드를 Claude가 자동 결정** | 사용자가 모드를 명시할 필요 없이 `is_template` 플래그만으로 SYSTEM_PROMPT의 [모드 결정]이 동작 |
| **결과를 JSON blocks로 출력 후 Delta 변환** | LLM이 Delta를 직접 생성하면 ops 포맷 오류가 잦음 → 추상 스키마(blocks) 후 안전한 변환기로 통과 |
| **sidecar JSON 파일 + extracted_data에도 delta 저장** | 디스크 파일은 백업, DB의 extracted_data는 빠른 조회 — 동기화는 `saveDocumentContent`에서 갱신 |
| **원본 업로드 파일은 실패해도 유지** | 사용자 자료이므로 부분 실패 시 재시도 가능하게 보존, sidecar만 정리 |

---

## 8. 추출이 자동화된 산출물 만들기 (선택)

수동 정리는 위와 같이 1회성이라 코드 변경 시 동기화가 필요합니다. 자동화하려면:

### 8-1. import 그래프만 빠르게 (pydeps)
```bash
pip install pydeps
pydeps show-gy-backend --max-bacon 3 --cluster -o backend_deps.svg
```
→ 모듈 단위 import 그래프 SVG. 단 DI 체인은 안 보임.

### 8-2. DI 체인 자동 추출 (커스텀 AST 스크립트)
- `api/v1/depends.py`를 `ast.parse` → 함수 정의의 `Depends(...)` 인자를 노드로 추출
- 클래스 생성자 시그니처에서 의존 타입 추출
- Mermaid `graph TD` 코드 생성 → 이 파일에 자동 갱신
- 약 100~150줄 스크립트면 충분. 필요하면 만들어드릴 수 있습니다.

### 8-3. 클래스 다이어그램 (pyreverse)
```bash
pip install pylint
pyreverse -o svg service/ -p showgy
```
→ `classes_showgy.svg`, `packages_showgy.svg` 생성.

---

## 9. 빠른 참조 카드

| 질문 | 답 |
|---|---|
| **새 엔드포인트 추가하려면?** | 1) `endpoints/business_router/*` 에 라우터 → 2) `Depends(get_*_service)`로 주입 → 3) `api/v1/api.py` include |
| **새 외부 의존을 주입하려면?** | `api/v1/depends.py`에 `get_*` 함수 추가 → 라우터에서 `Depends(get_*)` |
| **이 서비스가 어떤 DB 객체를 만지는지?** | Repository → `models import ...` 줄 확인 (예: `DocumentRepository`는 Document/DocumentRelation/RecentDocument/AllTrashDocument/UserTeam/ApproverPreference/DocumentProfile/PDFDocumentMetaData/Team/User) |
| **Redis 키 누가 쓰는지?** | `JwtRepository` (블랙리스트), `MailCRUD` (메일 코드), `ChatbotRepository` (세션 메모리), `CallLogMiddleware` (`stream:api_calls`) |
| **인증이 어디서 강제되는지?** | `get_current_user` Depends — Cookie 검증 + `JwtAuthService.verify_token_and_get_user` |
| **트랜잭션 경계는?** | 라우터 함수 단위. AsyncSession은 요청 스코프(`get_db` yield). 일부 라우터는 직접 `db.commit/rollback` (예: upload, approve) |

---

> 📎 **이 문서의 출처**: `api/v1/depends.py`, `api/v1/api.py`, `endpoints/**/*.py`, `service/**/*.py` (생성자 시그니처), `main.py`, `middleware/*`.
> 코드 변경 후 동기화 필요: 새 `Depends`/서비스 추가 시 §2 DI 그래프와 §4 매트릭스를 갱신하거나 §8의 AST 스크립트를 도입하세요.
