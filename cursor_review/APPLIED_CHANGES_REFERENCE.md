# Cursor(AI) 적용 변경 사항 정리

직접 수정·직렬화·최적화 기준을 잡기 위한 **실제로 반영된 변경** 요약입니다.  
(stash pop 누락 복구 + 문서/팀 스키마·경로·엔드포인트 보강)

---

## 1. 파일별 변경 요약

### 1.1 `schemas/__init__.py`
- **추가**: `from schemas.document_schema import DocumentTrashResponse`
- **`__all__` 추가**: `DocumentTrashResponse`, `TeamMemberDataResponse`, `TeamMemberEditResponse`, `TeamUserQuitResponse`
- **기준**: 외부에서 `from schemas import X` 로 쓸 스키마는 반드시 `__all__`에 넣기.

### 1.2 `schemas/document_schema.py`
- **DocumentTrashResponse**: 일반 class → Pydantic `BaseModel` 상속, `status`, `document_id` 필드
- **DocumentStatus**: 상수 클래스 추가 (`PENDING`, `EDITING`, `PENDING_APPROVAL`, `APPROVED`)
- **DocumentStatusUpdateRequest**: `status: Literal["pending", "approved"]` 로 편집 해제 시 허용 값만 수신
- **기준**: API 요청/응답은 모두 BaseModel; 허용 enum은 Literal 또는 상수 클래스로 명시.

### 1.3 `schemas/team_schema.py`
- **TeamMemberDataResponse**: `data: list` (멤버 목록)
- **TeamMemberEditResponse**: `status`, `team_data: TeamMemberDataResponse`
- **TeamUserQuitResponse**: `status: str`
- **TeamGenerateResponseData**: `team_code: str | None = None` 필드 추가
- **기준**: 서비스 반환 타입과 스키마 필드명/타입 일치시키기 (팀 생성 시 `team_code` 등).

### 1.4 `core/document_path.py`
- **get_pending_upload_path(team_id, original_filename)**  
  - 반환: `(Path, str)` — 저장용 절대 경로, DB 저장용 문자열  
  - 경로: `BASE_DIR / "teams" / team_id / "pending" / f"{uuid}_{original_filename}"`  
  - 디렉터리 생성: `mkdir(parents=True, exist_ok=True)`
- **move_published_to_trash**  
  - 경로: `/data/teams` 하드코딩 제거 → `BASE_DIR` 기준 `teams/{team_id}/published`, `.../members/{user_id}/trash`  
  - 원본 없을 때: `return False` 제거 → `raise DocumentPathError(detail="원본 파일이 존재하지 않습니다")`  
  - 성공 시 `return True`, 예외 시 `raise DocumentPathError(detail=str(e))`
- **import**: `uuid`, `DocumentPathError` 추가
- **기준**: 문서 경로는 한 곳(BASE_DIR) 기준; “파일 없음”은 예외로 처리하고 메시지 통일.

### 1.5 `core/exceptions.py`
- **DocumentPathError**: 기존 유지. `detail` 인자로 `message`에 포함.
- **기준**: 경로/파일 오류는 500 + 상세 메시지로 통일 (테스트는 `"원본 파일이 존재하지 않습니다"` 포함 여부로 검증).

### 1.6 `service/document/document_repo.py`
- **별칭**: `get_file_path_and_team_id = get_file_path_and_team_info` (서비스 호출명과 맞춤)
- **set_document_workflow_status(document_id, status)**: `Document.status` 업데이트 후 commit
- **기준**: repo는 “한 번에 한 가지 상태 변경 + commit” 단위로 두고, 서비스에서 조합.

### 1.7 `service/document/document_service.py`
- **start_editing(document_id, user_id)**: `document_id`를 int로 변환 후 `set_document_workflow_status(doc_id, "editing")`
- **release_editing(document_id, user_id, new_status)**: 동일하게 `set_document_workflow_status(doc_id, new_status)`
- **기준**: 라우터는 str(id) 수신 → 서비스에서 int 변환; 워크플로 상태 변경은 repo 한 메서드로 통일.

### 1.8 `api/v1/endpoints/business_router/document/document_router.py`
- **import**: `get_pending_upload_path`, `DocumentStatusUpdateRequest` 추가
- **upload**:  
  - `get_pending_upload_path(team_id, file.filename)`으로 `(save_path, path_for_db)` 획득  
  - 파일 쓰기: `save_path.parent.mkdir(...)`, `save_path.write_bytes(content)`  
  - `Document.file_path = path_for_db`, `status="pending"`
- **엔드포인트 추가**  
  - `PATCH /document/{document_id}/start-editing` → `start_editing` 호출, `{"status":"success", "message":"문서가 편집 중 상태로 변경되었습니다."}`  
  - `PATCH /document/{document_id}/status` → body `DocumentStatusUpdateRequest`, `release_editing` 호출, `{"status":"success"}`
- **기준**: 업로드 경로는 `document_path` 한 곳에서만 생성; ID는 라우터에서 str, 서비스에서 int.

### 1.9 `service/document/embedding_service.py` (신규)
- **TextProcessor.split_text(text, chunk_size)**: 고정 길이 청킹, 리스트 반환
- **EmbeddingProvider**:  
  - `sentence_transformers` 있으면 실제 모델 사용  
  - 없으면 더미 벡터 `[[0.0]*dim for _ in chunks]` 반환 (앱 로드만 가능하게)
- **기준**: 무거운 의존성은 선택 부담을 두고, 없을 때는 스텁으로 import/실행만 가능하게.

### 1.10 `service/document/vector_repo.py` (신규)
- **VectorRepository.add_documents(doc_id, embeddings, chunks)**: async no-op; `faiss` 없으면 그냥 return
- **기준**: 벡터 DB 연동이 없어도 앱/테스트가 돌아가도록 최소 인터페이스만 제공.

---

## 2. 직렬화·스키마 기준 (기준 잡을 때 참고)

| 구분 | 적용한 방식 | 권장 기준 |
|------|-------------|-----------|
| 응답 스키마 | Pydantic `BaseModel`, `response_model` 지정 | 모든 API 응답은 BaseModel 상속, 필드 타입 명시 |
| 요청 body | `DocumentStatusUpdateRequest`처럼 Literal로 허용값 제한 | enum/상태 값은 Literal 또는 Enum으로 검증 |
| 상태 상수 | `DocumentStatus.PENDING` 등 class 상수 | 서버/클라이언트 동일 문자열 사용, 한 곳에만 정의 |
| export | `schemas/__init__.py`에 `__all__`로 노출 | `from schemas import X` 쓸 때만 `__all__`에 추가 |
| document_id | 라우터: str, 서비스: int 변환 후 repo 호출 | 경로/쿼리는 str, DB 레이어만 int 사용 |

---

## 3. 최적화·구조 기준 (기준 잡을 때 참고)

| 구분 | 적용한 방식 | 권장 기준 |
|------|-------------|-----------|
| 경로 생성 | `document_path.get_pending_upload_path` 한 곳에서만 생성 | 업로드/이동 경로는 core 한 모듈에서만 만들기 |
| BASE_DIR | `document_path.BASE_DIR` 하나로 통일, move 시에도 동일 사용 | 하드코딩 `/data/teams` 제거, 나중에 config로 이전 가능 |
| 예외 | “파일 없음” → `DocumentPathError` raise, 메시지 문구 통일 | 비즈니스 실패는 예외로, 반환값으로 bool 혼용 지양 |
| repo 메서드 | `set_document_workflow_status` 하나로 status 변경 | 상태 변경은 한 메서드로, 서비스에서 조합 |
| 의존성 | embedding/vector 없어도 앱 로드되도록 스텁 | 선택 의존성은 try/except + 스텁으로 분리 |

---

## 4. 테스트와 맞춘 부분

- **document_path**: `get_pending_upload_path` 반환 `(Path, str)`, `BASE_DIR` 패치 시 임시 디렉터리 사용
- **move_published_to_trash**: 원본 없을 때 `DocumentPathError`, 메시지에 `"원본 파일이 존재하지 않습니다"` 포함
- **document_router**: `get_pending_upload_path`를 라우터에서 import해 테스트에서 `patch("...document_router.get_pending_upload_path")` 가능
- **start-editing / status**: 의존성 오버라이드로 `DocumentService` mock, 200/422 응답 및 호출 인자 검증

---

## 5. 아직 반영하지 않은 것 (CODE_REVIEW.md 등과 연계)

- **직렬화**: `DocumentTrashResponse.document_id` 타입 (현재 str, DB는 int 등) 통일 검토
- **최적화**: `BASE_DIR`을 `core.config`(예: `DOCUMENT_BASE_DIR`)에서 읽도록 이전
- **보안**: 문서 업로드/편집 시 `get_current_user`·팀 소속 검증
- **일관성**: `document_id`를 라우터에서 int로 받을지 str으로 통일할지 정책 정리

이 파일을 “직접 수정·직렬화·최적화” 기준 정할 때 참고용으로 쓰시면 됩니다.
