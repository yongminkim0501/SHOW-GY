# Show-Gy-AI 전체 구조 맵 (Version 1)

## 📋 목차
1. [서비스 개요](#서비스-개요)
2. [아키텍처 구조](#아키텍처-구조)
3. [API 엔드포인트](#api-엔드포인트)
4. [비즈니스 로직 흐름](#비즈니스-로직-흐름)
5. [워크플로우 상세](#워크플로우-상세)
6. [함수 구조](#함수-구조)
7. [데이터 모델](#데이터-모델)
8. [인프라 구성](#인프라-구성)

---

## 서비스 개요

**Show-Gy-AI**는 문서 분석 및 편집을 위한 AI 챗봇 서비스입니다. 사용자가 제공한 문서를 분석하여 주제문을 추출하고, 부정문을 선정한 후 최종적으로 문서를 편집하는 워크플로우를 제공합니다.

### 주요 기능
- 문서 입력 및 HTML 구조 파싱
- 금지어 필터링 및 입력 검증
- 주제문 자동 생성 (외부 검색 엔진 활용)
- 부정문 선정 (주제문과 맞지 않는 문장 식별)
- 문서 편집 (부정문 수정)
- 예외 처리 및 에러 핸들링

---

## 아키텍처 구조

```
┌─────────────────────────────────────────────────────────────┐
│                      FastAPI Application                     │
│                         (main.py)                            │
└───────────────────────┬─────────────────────────────────────┘
                        │
        ┌───────────────┴───────────────┐
        │                               │
┌───────▼────────┐            ┌─────────▼──────────┐
│  API Layer     │            │   Core Layer       │
│  (api/v1/)     │            │   (core/)          │
└───────┬────────┘            └─────────┬──────────┘
        │                               │
        │                       ┌───────▼──────────┐
        │                       │  Config          │
        │                       │  Exceptions      │
        │                       │  Security        │
        │                       └──────────────────┘
        │
┌───────▼──────────────────────────────────────────┐
│           Chatbot Service Layer                   │
│  ┌────────────────────────────────────────────┐  │
│  │  LangGraph Workflow Engine                 │  │
│  │  - Main Workflow                           │  │
│  │  - Sub Workflows                          │  │
│  │    • Main Topic Selection                 │  │
│  │    • Negative Selection                   │  │
│  │    • Edit Document                        │  │
│  │    • Exception Handling                  │  │
│  └────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────┐  │
│  │  Nodes (비즈니스 로직 단위)                 │  │
│  │  - Filtering Nodes                        │  │
│  │  - LLM Nodes                             │  │
│  │  - Transform Nodes                       │  │
│  └────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────┐  │
│  │  Tools (도메인별 기능)                      │  │
│  │  - Main Topic Tools                       │  │
│  │  - Negative Selection Tools              │  │
│  │  - Edit Tools                            │  │
│  │  - Filter Tools                          │  │
│  └────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────┐  │
│  │  Repositories (데이터 접근)                │  │
│  │  - Redis Repo                             │  │
│  │  - DB Repo                                │  │
│  │  - Google Search Repo                     │  │
│  │  - Naver Search Repo                      │  │
│  │  - Jina Reader Repo                       │  │
│  └────────────────────────────────────────────┘  │
└───────┬──────────────────────────────────────────┘
        │
┌───────▼──────────────────────────────────────────┐
│           Infrastructure Layer                    │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐       │
│  │  Redis   │  │  MariaDB │  │  Qdrant  │       │
│  └──────────┘  └──────────┘  └──────────┘       │
└──────────────────────────────────────────────────┘
```

---

## API 엔드포인트

### POST `/api/v1/chatbot/request`

문서 분석 및 편집 요청을 처리하는 메인 엔드포인트입니다.

**요청 스키마 (ChatRequest):**
```python
{
    "thread_id": str,        # 사용자 세션 ID
    "action": str,           # 작업 타입
    "query": Optional[str],  # 사용자 쿼리
    "document": Optional[str], # 문서 내용
    "topic_id": Optional[str], # 선택된 주제문 ID
    "negative_id": Optional[str] # 선택된 부정문 ID
}
```

**지원하는 Action 타입:**
- `first`: 초기 문서 분석 요청
- `selection_main_topic`: 주제문 선택
- `selection_negative_topic`: 부정문 선택
- `edit_document`: 문서 편집 실행
- `exception`: 예외 처리

**응답 스키마 (LLMResponse):**
```python
{
    "status": str,  # "success" | "exception"
    "data": Any     # 작업 결과 데이터
}
```

---

## 비즈니스 로직 흐름

### 전체 워크플로우 개요

```
사용자 요청
    │
    ▼
[1. 필터링] 금지어 검사
    │
    ▼
[2. 방향성 검사] 입력 유효성 검증 (임베딩 기반)
    │
    ▼
[3. 디스패처] LLM을 통한 의도 분류
    │
    ├─→ FIRST (문서 분석/편집 요청)
    │       │
    │       ▼
    │   [4. Light LLM] 문서 저장 및 키 생성
    │       │
    │       ▼
    │   [5. 주제문 선정 서브그래프]
    │       │   - 검색 쿼리 생성
    │       │   - 병렬 검색 (Google, Naver)
    │       │   - Jina를 통한 콘텐츠 추출
    │       │   - LLM을 통한 주제문 5개 생성
    │       │
    │       ▼
    │   [사용자 선택 대기] ← Interrupt
    │       │
    │       ▼
    │   [6. 부정문 선정 서브그래프]
    │       │   - 선택된 주제문 기반
    │       │   - 원본 문서와 비교
    │       │   - 부정문 식별
    │       │
    │       ▼
    │   [사용자 선택 대기] ← Interrupt
    │       │
    │       ▼
    │   [7. 문서 편집 서브그래프]
    │       │   - 부정문 수정
    │       │   - 최종 편집 결과 반환
    │
    └─→ EXCEPTION (예외 처리)
            │
            ▼
        [예외 서브그래프]
            - 에러 메시지 생성
            - 사용자 안내
```

---

## 워크플로우 상세

### 1. 메인 워크플로우 (workflow.py)

**노드 구성:**
```
START
  │
  ▼
[filtering] - 금지어 필터링
  │
  ▼
[direction_check_node] - 입력 방향성 검사 (임베딩)
  │
  ▼
[dispatcher] - LLM 기반 의도 분류
  │
  ├─→ [light_weight_llm] - 문서 저장
  │       │
  │       ▼
  │   [selection_main_topic] - 주제문 선정 서브그래프
  │       │
  │       ▼ (Interrupt: 사용자 선택 대기)
  │   [selection_negative_node] - 부정문 선정 서브그래프
  │       │
  │       ▼ (Interrupt: 사용자 선택 대기)
  │   [transform_to_edit] - 편집 준비
  │       │
  │       ▼
  │   [edit_sub_graph] - 편집 서브그래프
  │       │
  │       ▼
  │   [transform_from_edit] - 결과 변환
  │       │
  │       ▼
  │   END
  │
  └─→ [transform_to_exception] - 예외 변환
          │
          ▼
      [exception_sub_graph] - 예외 처리 서브그래프
          │
          ▼
      [transform_from_exception] - 결과 변환
          │
          ▼
      END
```

**라우팅 함수:**
- `first_decide_route`: 초기 라우팅 결정 (input_check && !f_word_check)
- `decide_route`: 메인 라우팅 (classification 기반)
- `selection_route`: 사용자 선택 기반 라우팅 (action 필드 기반)

### 2. 주제문 선정 서브그래프 (sub_main_topic_selection_workflow.py)

**노드 구성:**
```
START
  │
  ▼
[generate_search_node] - 검색 쿼리 생성
  │
  ▼
[parallel_search_node] - 병렬 검색
  │   ├─→ Google Search
  │   └─→ Naver Search
  │
  ▼
[Jina Content Extraction] - 웹 콘텐츠 추출
  │
  ▼
[input_document_dispatcher_node] - 입력 문서 필요 여부 판단
  │
  ├─→ [input_document_node] - 내부 문서 RAG (미구현)
  │
  └─→ [5_topic_sentence_node] - 주제문 5개 생성
          │
          ▼
        END
```

**주요 함수:**
- `generate_query_node`: 문서와 쿼리를 기반으로 검색어 생성
- `parallel_search_node`: Google, Naver 병렬 검색
- `topic_generation_node`: 검색 결과와 문서를 기반으로 주제문 생성

### 3. 부정문 선정 서브그래프 (sub_negative_selection_workflow.py)

**노드 구성:**
```
START
  │
  ▼
[check_main_topic_node] - 주제문 기반 부정문 선정
  │
  ▼
END
```

**주요 함수:**
- `check_main_topic_node`: 선택된 주제문과 원본 문서를 비교하여 부정문 식별

### 4. 문서 편집 서브그래프 (sub_edit_workflow.py)

**노드 구성:**
```
START
  │
  ▼
[edit_node] - 부정문 수정
  │
  ▼
END
```

**주요 함수:**
- `edit_node_by_negative_main_topic`: 부정문 리스트를 기반으로 문서 편집

### 5. 예외 처리 서브그래프 (sub_exception_workflow.py)

**노드 구성:**
```
START
  │
  ▼
[exception_dispatcher_node] - 예외 타입 분류
  │
  ├─→ [exception_filter_response_node] - 기본 예외 응답
  │
  └─→ [exception_query_analytics] - 고급 예외 분석 (Agent)
          │
          ▼
        END
```

---

## 함수 구조

### API Layer

#### `api/v1/endpoints/llm.py`
- `llm_request()`: 메인 API 엔드포인트 핸들러

#### `api/v1/depends.py`
- `get_db_session()`: DB 세션 의존성 주입
- `get_redis_client()`: Redis 클라이언트 의존성 주입

### Service Layer

#### `chatbot/sevice.py`
- `chatbot_request()`: 요청 타입에 따른 라우팅
- `first_action()`: 초기 문서 분석 액션
- `selection_main_topic()`: 주제문 선택 액션
- `selection_negative_topic()`: 부정문 선택 액션
- `edit_document()`: 문서 편집 액션
- `exception()`: 예외 처리 액션

### Node Functions

#### `chatbot/nodes/node.py`
- `dispatcher_node()`: LLM 기반 의도 분류
- `light_weight_llm_node()`: 문서 저장 및 키 생성
- `selection_negative_sentence_node()`: 부정문 선정 (미구현)

#### `chatbot/nodes/rule_node.py`
- `f_word_filter_node()`: 금지어 필터링
- `first_query_direction_check_node()`: 입력 방향성 검사 (임베딩)

#### `chatbot/nodes/sub_topic_selection_node.py`
- `generate_query_node()`: 검색 쿼리 생성
- `parallel_search_node()`: 병렬 검색 실행
- `input_document_node()`: 내부 문서 처리 (미구현)
- `topic_generation_node()`: 주제문 생성
- `input_document_dispatcher_node()`: 입력 문서 필요 여부 판단

#### `chatbot/nodes/sub_negative_selection_node.py`
- `check_main_topic_node()`: 주제문 기반 부정문 선정

#### `chatbot/nodes/sub_edit_node.py`
- `edit_node_by_negative_main_topic()`: 부정문 기반 문서 편집

#### `chatbot/nodes/sub_exception_node.py`
- `exception_first_response_node()`: 기본 예외 응답 생성
- `exception_dispatcher_node()`: 예외 타입 분류
- `analytics_node()`: 고급 예외 분석 (Agent 기반)

#### `chatbot/nodes/state_exchange_node.py`
- `transform_to_sub()`: 메인 → 서브그래프 변환 (주제문 선정)
- `transform_from_sub()`: 서브그래프 → 메인 변환 (주제문 선정)
- `transform_main_to_negative()`: 메인 → 서브그래프 변환 (부정문 선정)
- `transform_main_from_negative()`: 서브그래프 → 메인 변환 (부정문 선정)
- `transform_negative_to_edit()`: 메인 → 서브그래프 변환 (편집)
- `transform_main_from_edit()`: 서브그래프 → 메인 변환 (편집)
- `transform_main_to_exception()`: 메인 → 서브그래프 변환 (예외)
- `transform_main_from_exception()`: 서브그래프 → 메인 변환 (예외)

### Tool Functions

#### `chatbot/langchain_service/tools/tool.py`
- `save_data_in_redis()`: 문서를 Redis에 저장
- `first_start_call()`: HTML 트리를 Redis에 저장
- `get_ban_list()`: 금지어 리스트 조회
- `check_ban_list()`: 금지어 검사
- `check_ban_data()`: 문서 내 금지어 검사 (미구현)
- `save_sentence_unit()`: 문장 단위 저장

#### `chatbot/langchain_service/tools/main_topic_tool.py`
- `get_naver_list()`: Naver 검색 결과 조회
- `get_google_list()`: Google 검색 결과 조회
- `generate_search_query()`: 검색 쿼리 생성
- `get_url_content_by_jina()`: Jina를 통한 URL 콘텐츠 추출
- `generate_main_topic_sentence()`: 주제문 생성
- `get_data_in_jina_list()`: Jina 응답 데이터 가공
- `extract_final_response_sentence_candidate()`: 최종 주제문 후보 추출

#### `chatbot/langchain_service/tools/negative_selection_tool.py`
- `get_original_data()`: 원본 문서 조회
- `check_document_by_main_topic()`: 주제문 기반 부정문 식별

#### `chatbot/langchain_service/tools/edit_tool.py`
- `edit_tool_by_negative_sentence_not_reason()`: 부정문 기반 편집

#### `chatbot/langchain_service/tools/common_filter_tool.py`
- `f_word_filtering()`: 금지어 필터링
- `default_embedding()`: 기본 임베딩 벡터 생성
- `get_embedding()`: 텍스트 임베딩 생성
- `compare_threshold()`: 임베딩 유사도 임계값 비교
- `get_max_cos_operation()`: 최대 코사인 유사도 계산

### Repository Functions

#### `chatbot/langchain_service/repos/redis_common_repo.py`
- `save_redis_data()`: Redis 데이터 저장
- `get_redis_data()`: Redis 데이터 조회
- `delete_redis_data()`: Redis 데이터 삭제
- `save_document_sentences()`: 문서 문장 저장
- `get_document_as_sentence_list()`: 문장 리스트 조회
- `save_html_tree_to_redis()`: HTML 트리 저장
- `load_html_tree_from_redis()`: HTML 트리 로드
- `hset_struct_redis_data()`: 해시 구조 데이터 저장
- `hget_redis_data()`: 해시 데이터 조회

#### `chatbot/langchain_service/repos/google_repo.py`
- `get_google_search_site_list_repo()`: Google 검색 API 호출

#### `chatbot/langchain_service/repos/naver_repo.py`
- `get_naver_list_repo()`: Naver 검색 API 호출

#### `chatbot/langchain_service/repos/jina_reader_repo.py`
- `get_jina_data()`: Jina Reader API 호출

#### `chatbot/langchain_service/repos/db_common_repo.py`
- DB 관련 공통 함수들 (구현 필요)

### Route Functions

#### `chatbot/routes/route.py`
- `decide_route()`: 메인 라우팅 결정
- `conditional_input_document_route()`: 입력 문서 필요 여부 라우팅
- `selection_route()`: 사용자 선택 기반 라우팅
- `topic_selection_route()`: 주제문 선택 라우팅
- `negative_selection_route()`: 부정문 선택 라우팅
- `first_decide_route()`: 초기 라우팅 결정

---

## 데이터 모델

### State Models

#### `LangGraphState` (메인 워크플로우 상태)
```python
{
    "html_list": list[dict],           # HTML 구조 데이터
    "query": str,                       # 사용자 쿼리
    "input_docs_check": bool,          # 입력 문서 체크 여부
    "input_docs": str,                  # 입력 문서 내용
    "input_check": bool,                # 입력 유효성 검사 결과
    "f_word_check": bool,               # 금지어 검사 결과
    "action": str,                      # 사용자 액션
    "classification": str,              # LLM 분류 결과
    "approve_user": str,                # 승인자 정보
    "main_topic": str,                  # 선택된 주제문
    "redis_original_key": str,          # Redis 키
    "response_type": str,                # 응답 타입
    "final_response": Any               # 최종 응답 데이터
}
```

#### `MainTopicState` (주제문 선정 서브그래프 상태)
```python
{
    "main_topic": list[str],            # 검색 결과 주제 리스트
    "query": str,                       # 사용자 쿼리
    "input_docs_check": bool,           # 입력 문서 체크
    "input_docs": list[dict],           # 입력 문서 리스트
    "has_input_docs": bool,              # 입력 문서 존재 여부
    "search_query": str,                 # 생성된 검색 쿼리
    "redis_original_id": str,            # Redis 원본 ID
    "final_response": list               # 최종 주제문 리스트
}
```

#### `NegativeState` (부정문 선정 서브그래프 상태)
```python
{
    "redis_original_id": str,            # Redis 원본 ID
    "main_topic": str,                   # 선택된 주제문
    "negative_sentence_list": list[dict] # 부정문 리스트
}
```

#### `EditState` (편집 서브그래프 상태)
```python
{
    "redis_original_key": str,           # Redis 키
    "negative_sentence_list": list[dict], # 부정문 리스트
    "final_edit_response": list[dict]     # 최종 편집 결과
}
```

#### `ExceptionState` (예외 처리 서브그래프 상태)
```python
{
    "previous_action": str,              # 이전 액션
    "exception_query": str,               # 예외 쿼리
    "input_check": bool,                 # 입력 체크
    "f_word_check": bool,                # 금지어 체크
    "err_msg": str                       # 에러 메시지
}
```

### Schema Models

#### `ChatRequest`
```python
{
    "thread_id": str,                    # 사용자 세션 ID
    "action": str,                       # 액션 타입
    "query": Optional[str],              # 쿼리
    "document": Optional[str],           # 문서
    "topic_id": Optional[str],           # 주제문 ID
    "negative_id": Optional[str]         # 부정문 ID
}
```

#### `LLMResponse`
```python
{
    "status": str,                       # 상태
    "data": Any                          # 데이터
}
```

---

## 인프라 구성

### 데이터베이스

#### MariaDB
- **용도**: 사용자 데이터, 금지어 리스트 등 영구 저장
- **세션 관리**: `infra/db/local_develop_session.py` (개발용 SQLite)
- **프로덕션**: `infra/db/mariadb_session.py` (MariaDB)

#### Redis
- **용도**: 
  - 문서 임시 저장 (TTL: 86400초)
  - LangGraph 체크포인트 저장
  - 세션 상태 관리
- **구성**: `infra/redis/redis_config.py`
- **에러 핸들링**: `infra/redis/redis_error_check.py`

#### Qdrant (벡터 DB)
- **용도**: 임베딩 기반 검색 (구현 예정)
- **구성**: `infra/qdrant/config.py`

### 외부 API

#### Google Custom Search API
- **용도**: 웹 검색 결과 조회
- **구현**: `chatbot/langchain_service/repos/google_repo.py`

#### Naver Search API
- **용도**: 웹 검색 결과 조회
- **구현**: `chatbot/langchain_service/repos/naver_repo.py`

#### Jina Reader API
- **용도**: 웹페이지 콘텐츠 추출
- **구현**: `chatbot/langchain_service/repos/jina_reader_repo.py`

#### LLM APIs
- **Groq API**: 경량 모델 (llama-3.1-8b-instant)
- **OpenAI API**: 중량 모델 (gpt-4o, 예외 처리용)

---

## 주요 비즈니스 로직

### 1. 문서 분석 파이프라인

1. **문서 입력 및 파싱**
   - HTML 구조를 파싱하여 계층적 데이터 구조 생성
   - Redis에 저장 (고유 키 생성)

2. **검색 쿼리 생성**
   - 문서 내용과 사용자 쿼리를 분석
   - LLM을 통해 최적의 검색 쿼리 생성 (2-3개 명사 조합)

3. **병렬 검색**
   - Google, Naver 검색 엔진 동시 호출
   - 상위 결과만 선별 (각 1개씩)

4. **콘텐츠 추출**
   - Jina Reader를 통해 웹페이지 콘텐츠 추출
   - 700자 제한으로 요약

5. **주제문 생성**
   - 검색 결과와 원본 문서를 종합
   - LLM을 통해 주제문 5개 생성
   - JSON 형식으로 구조화

### 2. 부정문 선정 로직

1. **주제문 선택**
   - 사용자가 5개 주제문 중 하나 선택
   - 선택된 주제문을 메인 State에 저장

2. **부정문 식별**
   - 원본 문서를 문장 단위로 분리
   - 선택된 주제문과 각 문장을 비교
   - LLM을 통해 주제문과 맞지 않는 문장 식별
   - 부정문 ID, 문장, 이유를 구조화

3. **금지어 검사** (미구현)
   - 부정문 후보에 금지어 포함 여부 확인
   - 금지어가 포함된 경우 제외

### 3. 문서 편집 로직

1. **부정문 선택**
   - 사용자가 식별된 부정문 중 수정할 항목 선택
   - 선택된 부정문 리스트를 EditState로 전달

2. **문서 편집**
   - 원본 문서와 부정문 리스트를 LLM에 전달
   - 비즈니스 문맥에 맞게 수정된 문장 생성
   - JSON 형식으로 반환 (sentence_idx, editted_sentence)

3. **최종 결과 반환**
   - 수정된 문장 리스트를 원본 문서에 적용
   - 최종 편집된 문서 반환

### 4. 예외 처리 로직

1. **금지어 감지**
   - 입력 쿼리에서 금지어 검사
   - 감지 시 즉시 예외 처리

2. **입력 유효성 검사**
   - 임베딩 기반 유사도 계산
   - 임계값 미만 시 예외 처리

3. **의도 분류 실패**
   - LLM 분류 결과가 EXCEPTION인 경우
   - 예외 서브그래프로 라우팅

4. **고급 예외 분석** (Agent 기반)
   - 예외 쿼리를 분석하여 컨텍스트 생성
   - 원래 기능에 통합 시도

---

## 설정 및 환경 변수

### Core Settings (`core/config.py`)

```python
# API
API_V1_STR = "/api/v1"

# Database
MARIADB_HOST, MARIADB_PORT, MARIADB_USERNAME, 
MARIADB_PASSWORD, MARIADB_DATABASE

# Redis
REDIS_HOST, REDIS_PORT, REDIS_PASSWORD, 
REDIS_DB, REDIS_SSL

# Security
ALGORITHM, SECRET_KEY
ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_MINUTES

# LLM APIs
GROQ_API_KEY
HEAVY_MODEL = "llama-3.3-70b-versatile"
LIGHT_MODEL = "llama-3.1-8b-instant"

# External APIs
GOOGLE_SEARCH_API_KEY, GOOGLE_SEARCH_ENGINE_ID
NAVER_ID, NAVER_SECRET
JINA_API_KEY
OPEN_AI_API_KEY

# Cache
EXPIRY_TIME_SECONDS = 86400
```

---

## 보안 및 예외 처리

### 예외 클래스 (`core/exceptions.py`)

- `BaseCustomException`: 기본 예외 클래스
- `ActionError`: 잘못된 액션 타입
- `RedisRuntimeError`: Redis 연결 오류
- `GoogleAPIError`: Google API 오류
- `NaverAPIError`: Naver API 오류
- `JinaAPIError`: Jina API 오류
- `JsonDecoderErrorCall`: JSON 디코딩 오류
- 기타 내부 서버 오류 클래스들

### 에러 핸들링

- Redis 연결 오류: `@handle_redis_connection_error` 데코레이터
- API 오류: 각 Repository에서 예외 처리 및 재시도 로직
- LLM 오류: JSON 파싱 오류 처리

---

## 향후 개선 사항

### 미구현 기능
1. **입력 문서 RAG**: 내부 문서 데이터베이스 검색
2. **금지어 검사**: 부정문 선정 시 금지어 필터링
3. **Qdrant 통합**: 벡터 검색 기능
4. **Agent 도구**: 예외 처리용 Agent 도구 구현
5. **DB Repository**: MariaDB 연동 완성

### 개선 필요 사항
1. **에러 처리 강화**: 더 세밀한 예외 처리
2. **로깅 시스템**: 구조화된 로깅
3. **테스트 코드**: 단위 테스트 및 통합 테스트
4. **문서화**: API 문서화 (Swagger)
5. **성능 최적화**: 캐싱 전략 개선

---

## 버전 정보

- **Version**: 1.0
- **Last Updated**: 2026-01-27
- **Framework**: FastAPI, LangGraph
- **Python Version**: 3.8+

---

## 참고 사항

- 모든 비동기 함수는 `async def`로 정의
- LangGraph의 체크포인트 기능으로 상태 관리
- Interrupt 기능으로 사용자 입력 대기
- 서브그래프 패턴으로 모듈화된 워크플로우 관리
