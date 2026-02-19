# Show-GY Backend 코드 리뷰 보고서

전체 코드베이스를 훑어본 결과 발견된 **버그**, **로직 오류**, **보안/설계 이슈**를 정리했습니다.

---

## 1. 치명적 버그 (즉시 수정 권장)

### 1.1 Document 서비스 – 메서드명 불일치
- **위치**: `service/document/document_service.py` 22행
- **문제**: `self.repo.get_file_path_and_team_id(...)` 호출하지만, `DocumentRepository`에는 `get_file_path_and_team_info`만 존재함.
- **결과**: 런타임 `AttributeError`.
- **수정**: 호출부를 `get_file_path_and_team_info`로 통일하거나, repo에 `get_file_path_and_team_id` 별칭 추가.

### 1.2 Document 서비스 – update_document_status 반환값 사용
- **위치**: `service/document/document_service.py` 23~26행
- **문제**: `update_document_status`는 SQLAlchemy `Result` 객체를 반환하는데, `data.id`처럼 사용하고 있음. `Result`에는 `.id`가 없음.
- **결과**: `move_to_trash` 호출 시 `AttributeError`.
- **수정**: repo에서 `document_id` 또는 업데이트된 `Document` 객체를 반환하도록 변경하고, 서비스에서 그에 맞게 사용.

### 1.3 Document 업로드 – `is_delete` 미설정
- **위치**: `api/v1/endpoints/business_router/document/document_router.py` 32~38행
- **문제**: `Document` 모델의 `is_delete`는 `nullable=False`인데, `Document(...)` 생성 시 `is_delete`를 넣지 않음.
- **결과**: DB 삽입 시 NOT NULL 제약 위반 또는 기본값 없음으로 에러 가능.
- **수정**: `Document(..., is_delete=False)` 등으로 명시.

### 1.4 User 서비스 – 비밀번호 재설정 시 None 체크 누락
- **위치**: `service/user/user_service.py` 75~76행 `register_re_password`
- **문제**: `cur_user = await self.crud.get_by_user_id(user_id)`가 `None`일 수 있는데, 그대로 `re_password_edit(user=cur_user, ...)`에 넘김. repo에서 `user.hashed_pw = ...` 시 `NoneType` 접근.
- **결과**: 존재하지 않는 `user_id`로 재설정 요청 시 `AttributeError`.
- **수정**: `cur_user`가 `None`이면 `UserNotFound()` 등 적절한 예외 발생.

### 1.5 JWT Redis TTL 단위 오류
- **위치**: `service/jwt/token_redis_repository.py` 12행
- **문제**: `save_redis_data(..., exp=settings.REFRESH_TOKEN_EXPIRE_MINUTES)`. Redis `SETEX`는 **초(seconds)** 단위인데, 설정값은 **분(minutes)**.
- **결과**: 예를 들어 10080분(7일)이면 10080초(약 2.8시간)만 유효해, 리프레시 토큰이 의도보다 짧게 만료됨.
- **수정**: `exp=settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60` 등으로 초 단위로 변환.

### 1.6 Chatbot API – `astream_request_llm` 인자 누락
- **위치**: `api/v1/endpoints/business_router/chatbot/call.py` 28~32행
- **문제**: `astream_request_llm(self, session_id, query, document_html, user_id)`인데, 호출 시 `session_id`를 넘기지 않음.
- **결과**: `TypeError: missing 1 required positional argument: 'session_id'`.
- **수정**: `ChatbotRequest`에 `session_id`(선택) 추가하거나, 서비스에서 `session_id=None` 등 기본값으로 처리 후 내부에서 생성.

### 1.7 챗봇 서비스 – `request_llm`에서 parse_to_json_list 미대기
- **위치**: `service/chatbot/chatbot_service.py` 25행
- **문제**: `json_document = document_service.parse_to_json_list(document_html)` – `parse_to_json_list`는 `async`인데 `await` 없이 호출.
- **결과**: `json_document`가 coroutine 객체로 전달되어, LLM 요청 payload가 잘못됨.
- **수정**: `json_document = await document_service.parse_to_json_list(document_html)`.

### 1.8 챗봇 스트리밍 – `generated_title` 미초기화
- **위치**: `service/chatbot/chatbot_service.py` 77~101행 `stream_generator`의 `finally`
- **문제**: `generated_title`은 `data_json.get("type") == "metadata"`일 때만 설정되는데, `finally`에서 무조건 사용. 해당 타입이 한 번도 안 오면 `UnboundLocalError`.
- **수정**: 제너레이터 시작 시 `generated_title = ""` 등으로 초기화.

### 1.9 ChatbotRepository – `check_session_exists` 메서드 오류
- **위치**: `service/chatbot/chatbot_db.py` 66행
- **문제**: `return result.scalar() is not None` – SQLAlchemy `Result`에는 `scalar()`가 없음. `scalars().first()` 사용해야 함.
- **결과**: `AttributeError`.
- **수정**: `return result.scalars().first() is not None`.

### 1.10 ChatbotSession 모델 – 컬럼명 오타 및 Repository와 불일치
- **위치**: `models.py` 81행, `service/chatbot/chatbot_db.py` 27행
- **문제**: 모델은 `doucment_id`(오타), repository는 `document_id=document_id`로 생성자에 전달. SQLAlchemy는 컬럼명을 속성명으로 쓰므로 `document_id`는 인식되지 않음.
- **결과**: `ChatbotSession` 생성 시 `TypeError: unknown keyword argument 'document_id'` 또는 해당 컬럼이 비어 저장될 수 있음.
- **수정**: 모델 컬럼명을 `document_id`로 수정하거나, repo에서 `doucment_id=document_id`로 전달 (임시 대응).

### 1.11 Document repo – `formal_parse` 재귀 호출에 `await` 누락
- **위치**: `service/document/document_repo.py` 87행, 99행
- **문제**: `formal_parse`는 `async def`인데, `self.formal_parse(child)`, `self.formal_parse(grandchild)`를 `await` 없이 호출.
- **결과**: `children`에 리스트 대신 coroutine 객체가 들어가거나, `sub_blocks`가 coroutine이 되어 파싱 결과가 깨짐.
- **수정**: `await self.formal_parse(child)`, `await self.formal_parse(grandchild)`.

### 1.12 BanContext Repository – 컬럼명 및 upsert 로직
- **위치**: `service/document/ban_repo.py` 40행, 94~103행
- **문제**:
  - `BanContext` 모델은 `ban_context` 하나만 있는데, `create_banlist_context`에서 `ban_context_list=ban_context`로 전달 → 모델에 없는 키로 인해 에러 또는 무시됨.
  - `update_ban_context`는 항상 새 `BanContext`를 `add()`하는데, `approver_id`가 PK. 이미 있으면 중복 키 에러.
- **수정**: 생성 시 `ban_context=...` 사용, 업데이트는 기존 레코드 조회 후 `record.ban_context = ban_context` 후 commit 또는 merge/upsert 사용.

---

## 2. 로직/일관성 이슈

### 2.1 Team 서비스 – `member_edit` 반환 타입 불일치
- **위치**: `service/team/team_service.py` 15행
- **문제**: 리더가 아니면 `return False`로 반환하는데, 반환 타입은 `TeamMemberEditResponse`. API는 응답 스키마를 기대하므로 4xx + 메시지가 적절.
- **수정**: `raise NotMatchTeamLeader()` 등 예외로 처리.

### 2.2 예외 클래스 – `UserFailUpdate`에서 `detail` 미사용
- **위치**: `core/exceptions.py` 33~34행
- **문제**: `UserFailUpdate(detail: str)`인데 메시지는 고정 문자열 `"업데이트에 실패하였습니다."`만 사용.
- **수정**: `message=f"업데이트에 실패하였습니다. {detail}"` 등으로 detail 포함하거나, 로깅용으로라도 사용.

### 2.3 Document 라우터 – document_id 타입 불일치
- **위치**: `document_router.py` – `approve_document(doc_id: int)` vs `move_to_trash_document(document_id: str)`
- **문제**: 문서 ID를 엔드포인트마다 int/str 혼용. DB는 INTEGER.
- **수정**: 통일(권장: `int`로 받고 내부에서만 변환).

### 2.4 MailService – `match_email` 중복 정의
- **위치**: `service/oauth/mail_service.py` 15~28행, 56~65행
- **문제**: 같은 이름의 `match_email`이 두 번 정의되어, 두 번째만 유효. 첫 번째는 `check_user`가 None일 때 `check_user.user_id`에서 에러 가능.
- **수정**: 하나로 합치고, `check_user` None 처리(두 번째 정의처럼)를 포함.

### 2.5 Document 경로 불일치
- **위치**: `core/document_path.py` vs `document_router.py`
- **문제**: 업로드는 `"media"` 디렉토리, `move_published_to_trash`는 `Path("/data/teams/.../published/...")` 사용. 실제 파일 위치와 휴지통 이동 경로가 다름.
- **수정**: 업로드 경로·저장 정책과 휴지통 경로를 하나의 설정(예: `settings.MEDIA_DIR`, 팀/문서 경로 규칙)으로 맞추기.

### 2.6 create_team_directory 경로
- **위치**: `core/document_path.py` 4행
- **문제**: `BASE_DIR = Path("/show-gy-backend/document")` 하드코딩. 환경/배포 경로와 다를 수 있음.
- **수정**: `core.config.settings` 등에서 읽어오기.

---

## 3. 보안·설정

### 3.1 CORS – credentials와 allow_origins
- **위치**: `main.py` 15~22행
- **문제**: `allow_origins=["*"]`와 `allow_credentials=True` 동시 사용 시, 브라우저 규격상 credentials가 무시되거나 보안 이슈로 지적될 수 있음.
- **수정**: 운영 환경에서는 `allow_origins`를 실제 프론트 도메인 목록으로 제한하는 것이 좋음.

### 3.2 문서 업로드 – 인증/팀 소속 미검증
- **위치**: `document_router.py` `upload_document`
- **문제**: `team_id`, `approver_id`, `creator_id`를 쿼리/바디로만 받고, `get_current_user` 등으로 요청 사용자와 일치하는지 검증하지 않음. 임의 사용자 위장 가능.
- **수정**: 로그인 유저와 `creator_id` 일치 여부, 해당 팀 소속 여부 등 검증 추가.

---

## 4. 모델/스키마

### 4.1 ChatbotSession – 복합 PK 설계
- **위치**: `models.py` 78~85행
- **문제**: `id`와 `doucment_id` 모두 PK로 되어 있음. 주석에는 "document의 PK로 맞춰놨지만 VARCHAR로 바꿔야 함"이라고 되어 있어, 설계 정리가 필요해 보임.
- **권장**: PK를 (id, document_id) 등 명확히 하고, 오타 수정 및 타입 정리.

### 4.2 ChatMessage – role 필드 타입
- **위치**: `models.py` 90행
- **문제**: `role = Column(BOOLEAN, ...)` – True=user, False=chatbot. 동작은 가능하나, 나중에 역할이 늘어나면 확장이 어려움.
- **권장**: 필요 시 VARCHAR(10) 등으로 역할 코드 저장 검토.

### 4.3 BanWord / BanContext – approver_id nullable
- **위치**: `models.py` 68, 74행
- **문제**: `approver_id`가 `primary_key=True, nullable=True`로 되어 있음. PK에 null은 보통 비권장.
- **권장**: nullable=False 또는 별도 PK(id) + approver_id unique 등으로 정리.

---

## 5. 기타

### 5.1 get_soup_object / formal_parse 비동기
- **위치**: `service/document/document_repo.py`
- **문제**: `get_soup_object`, `formal_parse`는 I/O 대기나 CPU만 사용하는데 `async`로 정의됨. 동작은 하지만, 블로킹 작업이면 `asyncio.to_thread` 등으로 분리하는 편이 일관됨.
- **선택**: 유지해도 되나, CPU 부하가 크면 스레드 풀 실행 고려.

### 5.2 extraction 실패 시 status만 변경 후 commit
- **위치**: `service/document/extraction.py` 101~104행
- **문제**: 예외 시 `doc.status = "failed"` 후 `await db.commit()` 후 다시 `raise`. 롤백하지 않고 실패 상태만 저장하는 의도라면 괜찮으나, 트랜잭션 의미를 명확히 하는 것이 좋음.
- **권장**: 실패 시 commit할지, rollback할지 정책을 정하고 주석으로 명시.

### 5.3 depends – get_redis 반환값
- **위치**: `api/v1/depends.py` 31~35행
- **문제**: `get_redis()`가 `redis_client`(모듈 레벨 인스턴스)를 반환. 테스트 시 목으로 교체하기 어려운 구조.
- **권장**: 필요 시 `get_redis`를 팩토리/의존성으로 감싸서 테스트 시 교체 가능하게 할 수 있음.

---

## 요약

| 구분 | 개수 |
|------|------|
| 치명적 버그 | 12 |
| 로직/일관성 | 6 |
| 보안/설정 | 2 |
| 모델/스키마 권장 | 3 |
| 기타 | 3 |

우선 **1.1 ~ 1.12** 번 항목을 수정하면 런타임 에러와 잘못된 동작 대부분이 해소됩니다. 이어서 2번(로직/일관성), 3번(보안) 순으로 적용하는 것을 권장합니다.
