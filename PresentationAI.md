# show-gy-AI 발표 자료

> 캡스톤 발표용 AI 서비스 개요 — LangGraph 워크플로우 · 모델 라우팅 · Evaluator · 가치 제안

---

## 1. 한눈에 보는 AI 서비스

**show-gy-AI**는 LangGraph 기반 **문서 분석/편집/평가 워크플로우 엔진**입니다.

- **역할**: 챗봇 의도 분류 → LangGraph 상태 머신 실행 → 결과 표준화 응답
- **포지셔닝**: 사설망 안에서 백엔드가 호출하는 **stateless AI 마이크로서비스** (JWT 없음 — 백엔드가 권한 검증)
- **핵심 가치**: 비용 효율적 LLM 라우팅(Gemini/Groq/OpenAI/Claude/Internal 다중 백엔드) + 한국어 특화 스타일 평가

```
[show-gy-backend] ──사설망──► [show-gy-AI (FastAPI + LangGraph)]
                                    │
                                    ├── LangGraph Checkpointer (Redis/Memory)
                                    ├── Multi-LLM Router (Gemini/Groq/OpenAI/Claude)
                                    ├── External Search (Google/Naver/Jina)
                                    ├── FAISS + SBERT (한국어 임베딩)
                                    └── Evaluator (kiwipiepy 형태소 + 스타일 프로파일)
```

---

## 2. 기술 스택

| 영역 | 사용 기술 | 선택 이유 |
|---|---|---|
| Web | **FastAPI** (lifespan + async) | async I/O, OpenAPI |
| 워크플로우 | **LangGraph 0.4+** + Checkpointer | 상태 머신 + 멀티턴 세션 영속 |
| LLM (기본) | **Gemini 2.5 Flash** | 무료 한도(1M TPM, 1500 RPD)로 캡스톤 비용 0원 |
| LLM (보조) | Groq Llama 3.3 70B / OpenAI GPT-4o / Anthropic Claude / Internal | Task별 백엔드 분리 |
| 임베딩 | **sentence-transformers** (`snunlp/KR-SBERT-V40K-klueNLI-augSTS`) | 한국어 특화 |
| 형태소 | **kiwipiepy** | Evaluator의 한국어 토큰화 |
| 벡터 인덱스 | **FAISS-cpu** | 문서 유사도 검색 |
| 외부 검색 | Google Custom Search / Naver / Jina Reader | 다양한 출처 병렬 검색 |
| 세션 영속화 | **langgraph-checkpoint-redis** | thread_id별 멀티턴 |
| OCR | pix2tex (LaTeX OCR) | 수식 이미지 → LaTeX |
| 메트릭 | prometheus-client | 운영 가시성 |

---

## 3. 디렉토리 구조

```
show-gy-AI/
├── main.py                  # FastAPI 앱 + lifespan(checkpointer.asetup)
├── api/v1/
│   ├── api.py               # 라우터 집계 (/chatbot /evaluator /admin)
│   ├── depends.py           # DI (Redis, DB Session)
│   └── endpoints/
│       ├── llm.py           # /chatbot/request, /chatbot/editor/request, /evaluator/*
│       └── admin_router.py  # /admin/routing-snapshot (모델 라우팅 상태)
├── chatbot/
│   ├── sevice.py            # entry point — chatbot_request / chatbot_editor_request
│   ├── workflows/           # LangGraph 메인 + 서브 그래프 4개
│   │   ├── workflow.py             # 메인 그래프 (filtering→direction→style→dispatcher→...)
│   │   ├── sub_main_topic_selection_workflow.py
│   │   ├── sub_negative_selection_workflow.py
│   │   ├── sub_edit_workflow.py
│   │   ├── sub_exception_workflow.py
│   │   ├── redis_saver_config.py   # production 영속 checkpointer
│   │   └── local_memory_saver_config.py
│   ├── nodes/               # 노드 정의 (rule_node, sub_*_node 등)
│   ├── routes/              # decide_route, dispatcher_router, exception_route
│   ├── states/              # LangGraphState, state_exchange
│   ├── handlers/
│   │   └── simple_handlers.py  # summary/qa/general_chat/apply_leader_style/classify_intent
│   ├── config/
│   │   ├── llm.py           # fast_model, heavy_model 캐시
│   │   └── model_router.py  # Task별 백엔드/모델 라우팅
│   ├── prompts/             # ChatPromptTemplate 모음
│   ├── langchain_service/
│   │   ├── tools/           # exception_tool, edit_tool, main_topic_tool, ...
│   │   ├── repos/           # Google/Naver/Jina/Reranker/RedisCommon/DBCommon
│   │   └── rag_document/    # Quill 생성 프로토콜 PDF
│   ├── document_normalizer.py
│   └── metrics.py
├── evaluator/               # 스타일 평가 엔진 (한국어 특화)
│   ├── extractors/          # structure/tone/lexical/format/punctuation/profile
│   ├── scoring/             # sub_scores, aggregate, penalties, distances
│   └── config/
├── core/                    # config, exceptions, handlers, security, http_client
├── infra/                   # db / qdrant / redis 인프라 어댑터
├── middleware/              # PrometheusMiddleware
├── schemas/schema.py        # ChatRequest, LLMResponse, ...
└── images/                  # 워크플로우 다이어그램
```

---

## 4. 챗봇 Intent 체계 (8종)

| Intent | 핸들러 경로 | 응답 시간 | 설명 |
|---|---|---|---|
| **MAIN_TOPIC** | LangGraph 메인 그래프 | ~21s | 문서 주제 추출 (외부검색 + LLM 4회) |
| **NEGATIVE_SELECTION** | LangGraph 서브 그래프 | ~5s | 부정문/문제 문장 감지 |
| **EDIT_DOCUMENT** | LangGraph 서브 그래프 (surgical) | ~6s | 선택 문장 편집 (removed/edited 단위) |
| **SUMMARY** | `handle_summary` (단순) | ~4s | 문서 요약 1회 LLM 호출 |
| **QA** | `handle_qa` (단순) | ~3s | validate + answer 2단계 |
| **GENERAL_CHAT** | `handle_general_chat` | ~2.4s | 인사/도움말 |
| **APPLY_LEADER_STYLE** | `handle_apply_leader_style` | ~10s | 팀장 누적 스타일 전체 적용 (JSON 문장 단위) |
| **EXCEPTION** | `exception_node` → 재분류 | - | 서비스 범위 밖 (정중한 거절) |

### Intent 분류 최적화
1. **키워드 빠른 매칭** (LLM 호출 0회):
   - "팀장 스타일/팀장 톤/@@팀장" → `APPLY_LEADER_STYLE` (12개 패턴)
   - "요약/줄여/핵심만" → `SUMMARY`
   - "안녕/고마워" → `GENERAL_CHAT`
   - "분석/주제/이상한/부정문" → workflow 직행 (classify_intent 스킵)
2. **애매한 query만** LLM 분류기 호출 → 비용 최소화

---

## 5. LangGraph 메인 워크플로우

```
START → filtering(욕설/금칙어 필터)
      → direction_check(임베딩 유사도로 서비스 범위 판정)
      → style_intent(팀장 스타일 의도 감지 + style_directive 생성)
      → light_weight_llm(Redis에 문서 저장, 첫 입력 시)
      → dispatcher (조건부 라우팅)
           ├─ MAIN_TOPIC        → selection_main_topic (서브 그래프)
           │     └─ generate_query → parallel_search → topic_generation
           ├─ NEGATIVE_SELECTION → negative_selection (서브 그래프)
           │     └─ check_main_topic → negative 감지
           ├─ EDIT_DOCUMENT     → transform_to_edit → edit_sub_graph → transform_from_edit
           ├─ EXCEPTION         → exception_sub_graph (재분류)
           └─ RESPONSE          → response_node
      → heavy_weight_llm (필요 시 무거운 모델)
      → ban_check (final_response의 금칙어 마스킹 + ban_context LLM 판정)
      → END
```

### 노드별 역할
- **filtering**: 욕설/금칙어 1차 필터링 (LLM 호출 없음)
- **direction_check**: SBERT 임베딩으로 서비스 범위 판정 (문서 작성 도메인인지)
- **style_intent**: `@@팀장` 같은 팀장 스타일 적용 의도 감지 → 후속 노드에 `style_directive` 주입
- **light_weight_llm**: 첫 입력일 때만 Redis에 문서 저장 (state에 문서 컨텍스트 영속)
- **dispatcher**: state.intent에 따라 4개 서브 그래프로 분기
- **ban_check**: A 정책(스타일 명시 요청 시만, 금칙은 항상) — final_response에 ban_word 자동 마스킹

---

## 6. 서브 그래프 (4개)

### 6-1. `sub_main_topic_selection_workflow`
사용자가 "주제 추출/문서 분석" 요청 시:
1. `generate_query` — 문서 내용 기반 검색 쿼리 생성
2. `parallel_search` — Google + Naver + Jina 동시 호출
3. `topic_generation` — 검색 결과 + 문서 → 주제 후보 LLM 생성

### 6-2. `sub_negative_selection_workflow`
"부정문 찾아줘/이상한 문장" 요청 시:
1. `check_main_topic` — 문서 주제 컨텍스트 확보
2. 문장 단위로 negative 후보 추출
3. 사유 카드 형태로 반환 (Feedback 패널 표시용)

### 6-3. `sub_edit_workflow`
드래그 선택 편집 또는 surgical 편집 시:
- `intent`: rewrite / summarize / insert / delete / tone_change
- 입력: `before_text + selected_text + after_text`
- 출력: 편집된 텍스트만 (JSON/마크다운 금지 — 프롬프트로 강제)

### 6-4. `sub_exception_workflow`
서비스 범위 밖 요청을 다시 분류 (RESTART → light_weight_llm, EDIT → heavy_weight_llm, GENERAL → end)

---

## 7. 모델 라우팅 (Task별 LLM 분리)

`chatbot/config/model_router.py` — 환경변수로 **Task마다 LLM 백엔드를 다르게** 지정 가능.

지원 백엔드: **groq / gemini / openai / anthropic / internal**

| Task | 환경변수 | 기본 |
|---|---|---|
| 기본 빠른 모델 | `MODEL_BACKEND_DEFAULT_FAST` | gemini |
| 기본 무거운 모델 | `MODEL_BACKEND_DEFAULT_HEAVY` | gemini |
| Intent 분류/결정 | `MODEL_BACKEND_DECISION` | - |
| 검색 쿼리 생성 | `MODEL_BACKEND_SEARCH_QUERY` | - |
| 메인 주제 추출 | `MODEL_BACKEND_MAIN_TOPIC` | - |
| 부정문 선택 | `MODEL_BACKEND_NEGATIVE_SELECTION` | - |
| 편집 | `MODEL_BACKEND_EDIT` / `EDIT_FALLBACK` | - |
| 에디터 Delta | `MODEL_BACKEND_EDITOR_DELTA` | - |
| 제목 생성 | `MODEL_BACKEND_TITLE` | gemini(임시) |
| HTML 렌더링 | `MODEL_BACKEND_HTML_RENDER` | gemini(임시) |
| 예외 처리 | `MODEL_BACKEND_EXCEPTION` | gemini(임시) |

→ **운영 가치**: 비용/속도 민감한 작업은 Gemini, 정확도 중요한 작업은 Claude, 한국어 토큰 효율은 Groq Llama 등으로 Task 마다 최적화. `/admin/routing-snapshot`으로 현재 라우팅 스냅샷 조회.

---

## 8. 서비스 엔드포인트

| Method | Path | 설명 |
|---|---|---|
| POST | `/api/v1/chatbot/request` | **챗봇 통합 호출** (action 분기, LangGraph 실행) |
| POST | `/api/v1/chatbot/editor/request` | **드래그 선택 편집** (intent + before/selected/after) |
| POST | `/api/v1/chatbot/request/astream` | SSE 스트리밍 (실험) |
| POST | `/api/v1/evaluator/build-profile` | 텍스트 → 스타일 프로파일 JSON |
| POST | `/api/v1/evaluator/ocr-math` | 수식 이미지(base64) → LaTeX (pix2tex) |
| GET | `/api/v1/admin/routing-snapshot` | 모델 라우팅 + 환경 키 보유 여부 |
| GET | `/metrics` | Prometheus scrape |

> 챗봇 응답은 항상 `{response_type, data, status, title, message}` 정규화 포맷.
> 실패도 `200 + status:"error"` — 프론트 UX 끊김 방지.

---

## 9. Evaluator (스타일 평가 엔진)

문서의 **시각 스타일 외 텍스트 스타일** 을 6차원으로 정량화.

```json
{
  "version": "v1.0.0",
  "structure":   { "line_count", "bullet_line_ratio", "paragraph_count", ... },
  "tone":        { "ending_ratios", "dominant_style", "politeness" },
  "lexical":     { "connectives", "modality" },
  "format":      { "date_formats", "list_formats", "quote_formats" },
  "punctuation": { "punctuation_rate", "paren_density" }
}
```

### 추출 파이프라인 (`evaluator/extractors/`)
- `normalize.py` — 공백/특수문자 정규화
- `structure.py` — 줄/문단/불릿 비율
- `tone.py` — 종결어미/공손도 (kiwipiepy 형태소)
- `lexical.py` — 연결어, 완곡성
- `format.py` — 날짜/리스트/인용구 패턴
- `punctuation.py` — 부호 빈도

### 평가 파이프라인 (`evaluator/scoring/`)
- `distances/compute.py` — ref vs inp 프로파일 거리 계산
- `sub_scores.py` → `aggregate.py` — 차원별 부분 점수 통합
- `penalties.py` — 큰 차이에 페널티

→ 백엔드 `/document/{id}/evaluate`가 ref/inp profile 두 개를 묶어 호출.

---

## 10. 환경 변수 (`.env`)
```ini
# LLM
LLM_PROVIDER (gemini|groq|anthropic)
GROQ_API_KEY  GOOGLE_API_KEY  ANTHROPIC_API_KEY  OPEN_AI_API_KEY
MODEL_BACKEND_* / MODEL_NAME_*   # Task별 라우팅 오버라이드

# 외부 검색
GOOGLE_SEARCH_API_KEY  GOOGLE_SEARCH_ENGINE_ID  GOOGLE_SEARCH_URL
NAVER_ID  NAVER_SECRET  NAVER_URL  JINA_API_KEY

# DB / Redis (LangGraph Checkpointer)
MARIADB_*  REDIS_HOST/PORT/PASSWORD/DB/SSL

# 인프라
ENV(local|production)  CORS_ORIGINS  SECRET_KEY  ALGORITHM

# 사내 모델 (선택)
INTERNAL_MODEL_BASE_URL  INTERNAL_MODEL_API_KEY  INTERNAL_MODEL_NAME
```

---

## 11. 운영 가시성

### Prometheus 메트릭 (`/metrics`)
- HTTP 요청/응답 시간/상태
- 챗봇 노드별 처리 시간 (chatbot/metrics.py)
- 모델 라우팅 통계 (백엔드/모델별)

### `/admin/routing-snapshot`
- 현재 Task별 백엔드/모델 매핑
- 환경에 어떤 API 키가 설정돼 있는지 (true/false)
- 백엔드의 `/api/v1/admin/routing-snapshot`가 프록시

---

## 12. 테스트

- **123 passed** (test_simple_handlers 32 + test_evaluator 50 + 기존 41)
- 인메모리 SQLite + Mock LLM
- 워크플로우 노드 단위 / 핸들러 단위 / Evaluator 차원별

---

## 13. AI 서비스의 발표 포인트 (가치 제안)

1. **비용 0원 LLM 운영** — Gemini 2.5 Flash 무료 한도로 캡스톤 데모 전 구간 커버
2. **Task 단위 모델 라우팅** — 환경변수만으로 Claude/Groq/OpenAI/Internal 즉시 교체 가능 (벤더 종속 X)
3. **LangGraph 상태 머신** — 노드/엣지로 워크플로우를 명시적으로 표현 → 디버깅·시각화 용이
4. **세션 영속화** — Redis Checkpointer로 멀티턴 대화 끊김 없이 이어짐
5. **한국어 특화 스타일 평가** — kiwipiepy + 6차원 프로파일로 "톤이 비슷한가"를 정량화
6. **빠른 키워드 매칭 + LLM 폴백** — 명백한 의도는 LLM 없이 즉시 분기 → 응답 속도/비용 동시 절감
7. **A 정책의 분리된 표현** — `style_intent_node`(명시 요청 시만 스타일 적용) + `ban_check_node`(금칙은 항상) 으로 비즈니스 규칙을 노드로 캡슐화
8. **장애 격리** — 외부 검색/LLM 실패는 200 + error 포맷으로 흡수 → 백엔드/프론트 UX 안정
9. **드래그 편집(surgical edit)** — `removed_sentences`/`edited_sentences` 단위로 응답해 프론트 Quill에서 deleteText+insertText로 즉시 반영
10. **사설망 보안 모델** — 백엔드가 게이트웨이로 인증 책임을 가져가고, AI는 비즈니스에만 집중

---

> 📎 **출처 파일**: `main.py`, `api/v1/endpoints/llm.py`, `api/v1/endpoints/admin_router.py`,
> `chatbot/sevice.py`, `chatbot/workflows/workflow.py`, `chatbot/handlers/simple_handlers.py`,
> `chatbot/config/model_router.py`, `evaluator/extractors/profile.py`, `core/config.py`, `CHATBOT.md`
