# Document 관련 id / document_id 사용 점검

문서 도메인에서 **autoincrement `id`** 와 **`document_id`** 가 어디에 어떻게 쓰이는지만 정리한 점검 보고서입니다. (코드 변경 없음)

---

## 1. 모델 정의 정리

| 테이블/모델 | PK | document_id 역할 | 비고 |
|-------------|-----|------------------|------|
| **Document** | `id` (INTEGER, autoincrement) | 없음. 문서의 “문서 ID”는 곧 `Document.id` 하나뿐임. | `document_id` 컬럼 없음 |
| **DocumentRelation** | `id` (autoincrement) | `document_id` (INTEGER, FK) → Document.id 참조 | 문서–팀–작성자/승인자 매핑 |
| **PDFDocumentMetaData** | `document_id` (INTEGER, PK) | PK가 곧 Document.id와 1:1 (동일 값 가정) | 문서당 메타데이터 한 행 |
| **ChatbotSession** | (id, doucment_id) 복합 PK | `doucment_id` (오타) — 주석: "document의 PK로 맞춰놨지만 VARCHAR로 바꿔야 함" | Document.id 참조 의도, 타입/이름 불일치 |

**정리**: DB 상 “문서를 가리키는 값”은 **Document.id** 하나뿐이고, 다른 테이블은 이걸 FK 또는 1:1 PK로 저장할 때 **컬럼명**을 `document_id`(또는 오타 `doucment_id`)로 쓸 뿐이다. 별도의 “document_id”라는 다른 비즈니스 식별자는 없음.

---

## 2. API·라우터 레이어

| 위치 | 사용 이름 | 타입 | 실제 의미 |
|------|-----------|------|-----------|
| `POST /upload` | `new_doc.id` | int | Document.id (생성 직후) |
| `POST /approve/{doc_id}` | `doc_id` | **int** | Document.id (경로 파라미터) |
| `PATCH /document/{document_id}/trash` | `document_id` | **str** | Document.id (경로 파라미터) |
| `PATCH /document/{document_id}/start-editing` | `document_id` | **str** | Document.id |
| `PATCH /document/{document_id}/status` | `document_id` | **str** | Document.id |

**불일치**:
- **approve**만 `doc_id`(int), 나머지 문서 엔드포인트는 `document_id`(str).
- 같은 “문서 PK”인데 경로에서 **int vs str** 혼용.

---

## 3. 서비스·리포지토리 레이어

| 위치 | 파라미터/변수명 | 타입 | DB 사용처 |
|------|------------------|------|-----------|
| document_service.move_to_trash | `document_id` (인자) | str | repo에 그대로 전달 |
| document_service.move_to_trash | `data.id` → DocumentTrashResponse.document_id | — | **버그**: `update_document_status` 반환값은 Result. `data.id` 불가 → 런타임 에러 가능 |
| document_service.start_editing | `document_id` (str) → 내부에서 `doc_id = int(document_id)` | str → int | Document.id |
| document_service.release_editing | 동일 | str → int | Document.id |
| document_repo.get_file_path_and_team_info | `document_id` | **int** (타입 힌트) | Document.id, DocumentRelation.document_id |
| document_repo.set_document_workflow_status | `document_id` | int | Document.id |
| document_repo.check_document_writer | `document_id` | 타입 없음 (실제로 str 전달됨) | DocumentRelation.document_id |
| document_repo.update_document_status | `document_id` | 타입 없음 | Document.id (WHERE), is_delete 값 설정 |
| document_repo.update_document_status 반환 | — | Result | **문서가 아님**. `.id` 접근 시 오류. |
| extraction.run_extraction_pipeline | `doc_id` | int | Document.id |
| vector_repo.add_documents | `doc_id` | int | Document.id (벡터와 매핑) |

**불일치**:
- 서비스는 **str**로 받고, repo 중 `get_file_path_and_team_info`만 **int** 기대 → move_to_trash에서 str을 넘기면 타입 불일치.
- **move_to_trash**에서 `DocumentTrashResponse(document_id=data.id)`는 **반환값 오류**: `data`가 Result라 `data.id`가 없음.

---

## 4. 스키마(응답/요청) 필드

| 스키마 | 필드 | 타입 | 의미 |
|--------|------|------|------|
| DocumentResponse | `id` | int | Document.id (문서 PK) |
| DocumentTrashResponse | `document_id` | str | 문서 PK를 **문자열**로 노출 (실제 값은 Document.id) |

**불일치**:
- 같은 “문서 PK”를 **DocumentResponse에서는 `id`**, **DocumentTrashResponse에서는 `document_id`** 로 노출.
- Document.id는 DB에서 INTEGER인데, API에서는 한쪽은 int, 한쪽은 str.

---

## 5. 요약 표 (어디서 뭘 쓰는지)

| 구분 | Document.id 사용처 | "document_id" 이름 사용처 (값은 모두 Document.id) |
|------|--------------------|---------------------------------------------------|
| **모델** | Document.id (PK) | DocumentRelation.document_id (FK), PDFDocumentMetaData.document_id (PK), ChatbotSession.doucment_id (오타) |
| **라우터** | approve: doc_id (int), upload 반환: new_doc.id | trash/start-editing/status: 경로 변수 document_id (str) |
| **서비스** | start_editing, release_editing에서 int(document_id) 후 사용 | move_to_trash 인자 document_id (str), DocumentTrashResponse.document_id (반환 시 버그) |
| **Repo** | get_file_path_and_team_info(document_id), set_document_workflow_status(document_id), update_document_status(document_id), check 시 Document.id / DocumentRelation.document_id | 메서드 인자명 document_id (의미는 Document.id) |
| **스키마** | DocumentResponse.id (int) | DocumentTrashResponse.document_id (str) |

---

## 6. 정리 및 권장 (기준 잡을 때 참고)

- **의미**: 코드베이스 전반에서 “문서 식별자”는 **Document.id 하나**만 쓰면 됨. `document_id`는 이름만 다를 뿐 값은 동일.
- **타입 불일치**  
  - 라우터: approve는 int, 나머지는 str.  
  - 서비스: str 수신 후 start/release만 int로 변환, move_to_trash는 str 그대로 repo에 전달.  
  - Repo: get_file_path_and_team_info는 int, 나머지는 타입 미지정.  
  → **한 가지로 통일**하는 게 좋음 (예: 라우터는 모두 str 수신 → 서비스에서 한 번만 int 변환 후 repo는 전부 int).
- **버그**  
  - move_to_trash: `update_document_status` 반환값을 Document처럼 써서 `data.id` 사용 → Result에는 `.id` 없음.  
  - 휴지통 응답에 넣을 문서 ID는 **입력으로 받은 document_id**(또는 변환한 int)를 그대로 쓰는 쪽이 안전.
- **필드명 통일**  
  - 응답에서 문서 PK를 **항상 `id`로 할지**, **항상 `document_id`로 할지** 한 가지로 정하면 클라이언트/직렬화 기준 잡기 좋음.
- **모델**  
  - Document에 `is_delete` 컬럼이 있다면 모델에 명시; 없다면 repo의 `update_document_status(..., is_delete=True)`는 DB 스키마와 맞는지 확인 필요.
  - ChatbotSession.`doucment_id`: 오타 수정 및 Document.id와 타입 일치 여부 검토 권장.

---

## 7. 수정 반영 (통일 적용 후)

- **라우터**: 문서 관련 경로 파라미터를 모두 `document_id: str`로 통일. `POST /approve/{doc_id}` → `POST /approve/{document_id}` 로 변경하고, 핸들러 내부에서 `doc_id = int(document_id)` 로 한 번만 변환 후 사용.
- **서비스**: `move_to_trash`에서 인자 `document_id`(str)를 맨 앞에서 `doc_id = int(document_id)` 로 변환하고, repo 호출은 전부 `doc_id`(int)로 통일. 반환값은 `DocumentTrashResponse(document_id=document_id)` 로 요청으로 받은 문자열을 그대로 사용 (기존 `data.id` 버그 제거). 휴지통 이동 시 `file_name=Path(file_path).name` 으로 basename만 전달.
- **Repo**: `check_document_writer(user_id, document_id: int)`, `update_document_status(document_id: int) -> None` 타입 힌트 추가. `update_document_status` 반환값 제거.
- **테스트**: `test/document/` 17개 통과.

점검 후 위 7번과 같이 통일 수정을 반영한 상태입니다. 직접 수정·직렬화·최적화 기준 잡을 때 참고용으로 쓰시면 됩니다.
