# show-gy-AI (챗봇/평가 서버) 현황

> 최종 업데이트: 2026-04-15 | 브랜치: `temp/0412`

## 기술 스택
- FastAPI + LangGraph (상태 머신 워크플로우)
- Gemini 2.5 Flash (LLM_PROVIDER 환경변수로 Groq 전환 가능)
- sentence-transformers (한국어 임베딩: snunlp/KR-SBERT-V40K-klueNLI-augSTS)
- kiwipiepy (한국어 형태소 분석 — Evaluator)
- FAISS (벡터 인덱스)
- Prometheus client (챗봇 메트릭)

## 챗봇 Intent 체계 (8종)

| Intent | 핸들러 | 경로 | 설명 |
|---|---|---|---|
| MAIN_TOPIC | LangGraph workflow | 워크플로우 | 문서 주제 추출 (검색+LLM) |
| NEGATIVE_SELECTION | LangGraph workflow | 워크플로우 | 부정문 감지 |
| EDIT_DOCUMENT | LangGraph workflow | 워크플로우 | 선택 문장 편집 |
| FLEX_DOCUMENT | `handle_flexible_document_task` | simple handler | 자유 문서 작업 fallback (요약/검색/수정/추가) |
| SUMMARY | `handle_summary` | simple handler | 문서 요약 (LLM 1회) |
| QA | `handle_qa` | simple handler | 문서 질의응답 (validate+answer) |
| GENERAL_CHAT | `handle_general_chat` | simple handler | 인사/도움말 |
| APPLY_LEADER_STYLE | `handle_apply_leader_style` | simple handler | 팀장 스타일 전체 적용 (surgical) |
| EXCEPTION | 거절 | - | 서비스 범위 밖 |

## Intent 분류 최적화
1. 키워드 빠른 매칭 (LLM 호출 없이):
   - 팀장 스타일: 12개 패턴 즉시 → APPLY_LEADER_STYLE
   - 자유 문서 작업: "요약/추가/수정/검색/설명" → FLEX_DOCUMENT
   - 인사: "안녕/고마워" → GENERAL_CHAT
   - 워크플로우: "분석/주제/부정문/문제 문장" → workflow 직행 (classify_intent 스킵)
2. 애매한 query만 LLM 분류기 호출

## 워크플로우 노드 구조
```
START → filtering(욕설/금칙어) → direction_check(임베딩 유사도)
  → light_weight_llm(Redis 문서 저장) → dispatcher
  → MAIN_TOPIC: generate_query → parallel_search(Google/Naver/Jina) → topic_generation
  → NEGATIVE_SELECTION: check_main_topic → negative 감지
  → EDIT_DOCUMENT: edit_sub_graph (surgical 삭제)
  → EXCEPTION: exception_node → 재분류
```

## 주요 엔드포인트

| Method | Path | 설명 |
|---|---|---|
| POST | `/api/v1/chatbot/request` | 챗봇 통합 호출 |
| POST | `/api/v1/chatbot/editor/request` | 드래그 선택 편집 |
| POST | `/api/v1/evaluator/build-profile` | 문서 프로파일 생성 |
| POST | `/api/v1/evaluator/evaluate` | 평가 실행 |

## Evaluator 프로파일 구조
```json
{
  "version": "v1.0.0",
  "structure": { "line_count", "bullet_line_ratio", "paragraph_count", ... },
  "tone": { "ending_ratios", "dominant_style", "politeness" },
  "lexical": { "connectives", "modality" },
  "format": { "date_formats", "list_formats", "quote_formats" },
  "punctuation": { "punctuation_rate", "paren_density" }
}
```

## 환경변수 (.env)
```
LLM_PROVIDER (gemini/groq/anthropic), GROQ_API_KEY, GOOGLE_API_KEY, ANTHROPIC_API_KEY
GOOGLE_SEARCH_API_KEY, GOOGLE_SEARCH_ENGINE_ID, GOOGLE_SEARCH_URL
NAVER_ID, NAVER_SECRET, NAVER_URL, JINA_API_KEY, OPEN_AI_API_KEY
MARIADB_*, REDIS_*, SECRET_KEY, ALGORITHM, ENV
```

## 테스트
- **123 passed** (test_simple_handlers 32 + test_evaluator 50 + 기존 41)

## 응답 속도 벤치마크
| API | 응답 시간 | 비고 |
|---|---|---|
| summary | ~4s | Gemini 1회 호출 |
| qa | ~3s | validate + answer |
| general_chat | ~2.4s | validate + 응답 |
| leader_style | ~10s | JSON 문장 단위 생성 |
| first_workflow (분석) | ~21s | 외부 검색 + LLM 4회 (구조적 하한) |
