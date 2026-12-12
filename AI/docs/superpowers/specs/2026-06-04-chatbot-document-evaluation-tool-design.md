# 챗봇 문서 평가(Quality Gate) 도구 — 설계 스펙

- 날짜: 2026-06-04
- 작업 브랜치: `feat/model-eval-tool` (← `origin/feat/model`)
- 범위: 로컬 전용 (push/PR 없음)
- 레포: 주로 `show-gy-AI`, 백엔드는 1줄 passthrough만

---

## 1. 목적 / 배경

현재 정량 점수 평가(`evaluator.score_profiles`, eval_models)는 **vLLM 기반 별도 모델 서버**로만 동작하고, **챗봇 도구로는 노출돼 있지 않다.** 챗봇에서 "이 문서 평가해줘"는 LLM 자유 발화로만 처리된다(룰베이스 점수 미사용).

이 작업은:
1. eval_models의 **vLLM 의존을 걷어낸 순수 룰베이스 평가 함수**를 만들고(마이그레이션/리팩토링),
2. **팀장(approver) 누적 프로필**을 기준으로 점수를 계산하는 **챗봇 도구**를 추가하고,
3. 점수 결과를 **챗봇 dispatcher LLM(Gemini Flash 라우팅)** 이 받아 자연어 피드백으로 응답하게 한다.

비목표(YAGNI): eval_models 모델 서버 삭제, 백엔드 집계 로직 추가, 새 DB 테이블/마이그레이션, 프론트 변경.

---

## 2. 핵심 설계 결정 (확정됨)

| 결정 | 선택 | 이유 |
| --- | --- | --- |
| 점수 산출 | 룰베이스 `score_profiles` 재사용 | 결정적·무료·기존 구조 재활용 |
| 기준 프로필 | **팀장 승인문서 프로필 누적 집계** | "팀 스타일" 견고성 |
| 집계 위치 | **AI 조회 시점 집계** (백엔드 저장 X) | 집계 로직을 `evaluator` 한 곳에 응집, 단일 진실원(per-doc 프로필) |
| 기준 식별자 | 백엔드가 `approver_id` 1필드 passthrough | AI는 team_id/doc_id를 안 받음. 기존 "팀장 설정 블록" 확장 |
| 피드백 생성 | dispatcher LLM(Gemini Flash 라우팅)이 직접 | chat-first 아키텍처 부합, 추가 모델 호출 없음 |
| DB 세션 | eval repo가 `SessionLocal`로 자체 세션 | LangGraph state에 세션 못 실음(직렬화 불가) |

---

## 3. 데이터 흐름

```text
사용자: "이 문서 평가해줘"
  │
dispatcher LLM ──(tool_call)──► evaluate_document_tool(state)
  │                                  1. text  = html_to_text(state.document)
  │                                  2. approver_id = state.approver_id
  │                                  3. profiles = repo.get_approved_profiles_by_approver(approver_id)   # 자체 세션
  │                                  4. reference = aggregate_profiles(profiles)                          # evaluator
  │                                  5. report   = evaluate_against_reference(text, reference)            # evaluator
  │                                  6. Command(ToolMessage = 점수/영역별 JSON)
  ▼
dispatcher LLM (다음 iteration) ── ToolMessage(점수 데이터) 읽고 ──► 자연어 피드백 응답
```

---

## 4. 컴포넌트별 명세

### 4.1 `evaluator/aggregation/profile_aggregate.py` (신규)

```python
def aggregate_profiles(profiles: list[dict]) -> dict
```
- 입력: 여러 `DocumentProfile.profile_data` dict 리스트 (v1.0.0 스키마)
- 출력: 동일 스키마의 **단일 집계 프로필** (`version="v1.0.0"`)
- 빈 리스트면 `ValueError` (호출부가 cold-start로 처리)
- 영역별 집계 규칙 (`DEFAULT_CONFIG.feature_types` 기준):

| feature_type | 대상 | 집계 |
| --- | --- | --- |
| numeric | structure.*, punctuation.* | 산술 평균 |
| distribution | tone.ending_ratios | 키별 비율 평균 (합 1 정규화) |
| categorical | tone.dominant_style/politeness, lexical.modality | 집계 분포에서 파생(dominant_style=평균분포 argmax) / 최빈값 |
| set | lexical.connectives, format.*_formats | **다수결**: 문서의 ≥50%에 등장한 항목만 포함 |

- 누락 키 방어: 각 영역 dict 없으면 빈 dict 취급(extractor default와 동일).

### 4.2 `evaluator/evaluate.py` (신규)

```python
def evaluate_against_reference(text: str, reference_profile: dict, config: dict | None = None) -> dict
```
- `build_profile(text)` → 입력 프로필
- `score_profiles(reference_profile, input_profile, config)` → 결과
- 반환(트림):
```python
{
  "final_score": float,
  "category_scores": {structure, tone, lexical, format, punctuation},
  "penalties": [...],
  "input_profile_version": str,
  "reference_profile_version": str,
}
```
- 이게 "평가 구조의 순수 함수화" = eval_models 로직에서 **vLLM 제거 버전**. eval_models 서버는 건드리지 않음(존치).

### 4.3 `chatbot/langchain_service/repos/db_common_repo.py` (구현 — 현재 빈 스텁)

```python
def get_approved_profiles_by_approver(approver_id: str) -> list[dict]
```
- 자체 세션(`SessionLocal`)을 열어 raw SQL 조회 후 닫음 (동기 → 호출부에서 `asyncio.to_thread`)
- 쿼리:
```sql
SELECT dp.profile_data
FROM document_profile dp
JOIN document_relation dr ON dr.document_id = dp.document_id
JOIN document d           ON d.id = dp.document_id
WHERE dr.approver_id = :approver_id
  AND d.status = 'approved'
  AND d.is_archived = 0
```
- `profile_data`(JSON 컬럼)를 dict 리스트로 반환. 없으면 `[]`.
- 컬럼 근거: `document_profile(document_id, profile_data)`, `document_relation(document_id, approver_id)`, `document(id, status, is_archived)`.

### 4.4 `chatbot/agents/tools/evaluate_document_tool.py` (신규)

```python
@tool
async def evaluate_document_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command
```
- docstring: "사용자가 *현재 문서를 팀장 기준으로 평가/점수내달라*고 요청한 경우 호출."
- 처리:
  1. `text = html_to_text(state.document)` — 빈 본문이면 안내 ToolMessage 반환
  2. `approver_id = state.approver_id` — 없으면 degraded(아래 §5)
  3. `profiles = await asyncio.to_thread(get_approved_profiles_by_approver, approver_id)`
  4. 빈 리스트 → cold-start degraded(§5)
  5. `reference = await asyncio.to_thread(aggregate_profiles, profiles)`
  6. `report = await asyncio.to_thread(evaluate_against_reference, text, reference)`
  7. `Command(update={"messages":[ToolMessage(content=<점수 JSON 요약>, tool_call_id=...)]})`
- **ToolMessage content**: dispatcher LLM이 읽고 피드백을 쓸 수 있도록 `final_score`, `category_scores`, 가장 낮은 영역 등을 한국어 친화 JSON/텍스트로 직렬화. (적용/재작성 도구가 아니라 **분석 결과 전달 도구**이므로 `revised_document` 없음)

### 4.5 `chatbot/agents/tools/html_to_text.py` 또는 util (신규/재사용)

- `html_to_text(html: str) -> str`: 태그 제거 + 블록 요소 줄바꿈 보존(structure 왜곡 방지).
- 기존 파서(`_delta_to_sentence_tree`, `restore_markdown_format_tool`) 재사용 가능성 먼저 확인; 없으면 BeautifulSoup(`get_text` + 블록 개행) 경량 구현.

### 4.6 배선 변경

- `chatbot/agents/tools/__init__.py`: `TOOLS`에 `evaluate_document_tool` 추가.
- `chatbot/states/state.py`: `LangGraphState`에 `approver_id: str = Field(default="")` 추가.
- `chatbot/sevice.py`: `initial_state`의 "백엔드에서 전달받은 팀장 설정" 블록에 `"approver_id": getattr(request, "approver_id", None) or ""` 1줄.
- `schemas/schema.py`: `ChatRequest`에 `approver_id: Optional[str] = None` 추가.
- **백엔드(show-gy-backend)**: 챗봇 요청 payload 구성부에 `approver_id` 포함 (이미 보유한 값, 1줄 passthrough). style_profile을 넣는 바로 그 지점.

### 4.7 Gemini Flash 사용 (설정 사항, 코드 변경 아님)

dispatcher LLM은 `model_router.get_chat_model`로 결정된다. **Gemini Flash로 피드백을 생성하려면 dispatcher 태스크의 백엔드/모델 env를 gemini/flash로 지정**하면 된다 (예: `MODEL_BACKEND_DEFAULT_FAST=gemini`, `MODEL_NAME_DEFAULT_FAST=gemini-2.x-flash`). gemini 백엔드(`ChatGoogleGenerativeAI`)는 이미 배선돼 있으므로 코드 변경 없음. 도구 설계는 모델 무관(dispatcher가 무엇이든 ToolMessage의 점수 데이터로 피드백을 쓴다).

---

## 5. 에러 / degraded 정책

| 상황 | tool 동작 |
| --- | --- |
| `state.document` 비어있음 | ToolMessage: "평가할 문서 본문이 없습니다." (점수 없음) |
| `approver_id` 없음 | ToolMessage: 정량 평가 불가 안내 → dispatcher가 정성 평가로 대체 |
| 승인 문서 0건(cold-start) | ToolMessage: "아직 팀장 기준 문서가 없어 정량 점수를 낼 수 없습니다." → 정성 평가 대체 |
| 집계/점수 예외 | 로그 + ToolMessage: 평가 실패 사유 (dispatcher가 자연 응답) |

→ 어떤 경우에도 tool은 예외를 밖으로 던지지 않고 ToolMessage로 변환(dispatcher 루프 보호).

---

## 6. 테스트

- `aggregate_profiles`: numeric 평균 / distribution 정규화 / set 다수결(≥50%) / categorical 최빈 / 빈 리스트 ValueError.
- `evaluate_against_reference`: 동일 프로필→고득점, 다른 프로필→저득점, 반환 키 계약.
- `html_to_text`: 블록 개행 보존, 태그 제거.
- repo: (가능하면) SQLite/모의 또는 쿼리 문자열 단위 검증.
- tool: degraded 4종 분기 + 정상 경로(모의 repo 주입).
- 기존 `chatbot/test/unit_test/test_evaluator.py` 패턴 따름.

---

## 7. 영향 범위 요약

| 파일 | 변경 |
| --- | --- |
| `evaluator/aggregation/profile_aggregate.py` | 신규 |
| `evaluator/evaluate.py` | 신규 |
| `chatbot/langchain_service/repos/db_common_repo.py` | 구현 |
| `chatbot/agents/tools/evaluate_document_tool.py` | 신규 |
| `chatbot/agents/tools/html_to_text.py`(또는 util) | 신규/재사용 |
| `chatbot/agents/tools/__init__.py` | TOOLS 등록 |
| `chatbot/states/state.py` | `approver_id` 필드 |
| `chatbot/sevice.py` | initial_state 매핑 1줄 |
| `schemas/schema.py` | ChatRequest 필드 |
| `show-gy-backend` (요청 구성부) | `approver_id` passthrough 1줄 |

eval_models 모델 서버 / 백엔드 승인·누적 로직 / 프론트: **변경 없음**.
