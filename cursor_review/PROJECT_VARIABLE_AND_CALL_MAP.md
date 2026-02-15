# Show-GY Backend · 변수 정리 및 호출/직렬화 지도

프로젝트 내 **사용 변수**, **함수 호출 관계**, **직렬화 추적**용 지도입니다.

---

## 1. 프로젝트 구조 (진입점)

```
main.py
  └── app (FastAPI)
        ├── api.v1.api.router (prefix=API_V1_STR)
        │     ├── user.router      (사용자 CRUD)
        │     ├── auth.router     (인증, 팀 생성/참가, 이메일)
        │     ├── call.router     (챗봇)
        │     ├── ban.router      (밴 리스트)
        │     └── document.router  (prefix=/document, 문서 업로드/승인/휴지통/편집)
        └── database.local_develop_session.get_db  (세션 팩토리)
```

---

## 2. 의존성 주입 (depends) 흐름

| 의존성 함수 | 반환 타입 | 사용하는 하위 의존성 |
|-------------|-----------|------------------------|
| `get_db` | AsyncSession | — |
| `get_user_crud` | UserCRUD | get_db |
| `get_redis` | redis_client | — |
| `get_redis_client` | RedisClient | get_redis |
| `get_jwt_repository` | JwtRepository | get_redis_client |
| `get_JwtAuthService` | JwtAuthService | get_user_crud, get_jwt_repository |
| `get_user_service` | UserService | get_user_crud, get_jwt_repository |
| `get_mail_crud` | MailCRUD | get_redis_client |
| `get_mail_sender` | MailSender | — |
| `get_not_login_mail_service` | MailService | get_mail_crud, get_mail_sender |
| `get_mail_service` | MailService | get_user_crud, get_mail_crud, get_mail_sender |
| `get_current_user` | User | oauth2_scheme, get_JwtAuthService |
| `get_team_crud` | TeamCRUD | get_db |
| `get_team_service` | TeamService | get_team_crud |
| `get_not_login_user_service` | UserService | get_user_crud |
| `get_ban_repo` | BanRepository | get_db |
| `get_ban_service` | BanService | get_ban_repo |
| `get_document_repo` | DocumentRepository | get_db |
| `get_document_service` | DocumentService | get_document_repo |
| `get_chatbot_repo` | ChatbotRepository | get_db |
| `get_chatbot_service` | ChatBotService | get_chatbot_repo, get_document_service |

---

## 3. 도메인별 변수 · 호출 · 직렬화

### 3.1 User (사용자)

**라우터** `api/v1/endpoints/business_router/user/user.py`

| 엔드포인트 | 요청 변수(직렬화) | 응답 스키마 | 호출 서비스 메서드 |
|------------|-------------------|-------------|---------------------|
| POST /user | `UserCreate` (body) | UserCreateResponse | UserService.create_user(user) |
| PATCH /user/me | `UserUpdate` (body), `current_user` (Depends) | UserUpdateResponse | UserService.update_user(user, current_user) |
| DELETE /user/me | `current_user` (Depends) | UserDeleteResponse | UserService.delete_user(current_user) |
| POST /user/re-password | `UserRePasswordRequest` (body): user_id, user_pw | UserRePassword | UserService.register_re_password(re_form.user_id, re_form.user_pw) |

**스키마 변수 (user_schema)**

- **UserCreate** (요청): user_id, user_pw, last_name, first_name, nickname, email  
- **UserUpdate** (요청): user_pw?, last_name?, first_name?, nickname?, email?  
- **UserRePasswordRequest**: user_id, user_pw  
- **UserCreateResponse**: status, message?, data?(UserResponseData)  
- **UserUpdateResponse**: status, message?, data?(UserUpdateResponseData)  
- **UserDeleteResponse**: status, message?, data?(UserDeleteResponseData: user_id)  
- **UserLoginResponse** / **UserLoginResponseData**: access_token, refresh_token, token_type, user_id, nickname, last_name, first_name, email, register_date  
- **UserIDCheckResponse**: message  
- **IdVerificationRequest**: user_id  

**서비스 → 리포지토리 호출**

- `UserService.create_user(user)` → crud.get_by_user_id(user.user_id), crud.set_user(user_data, hashed_pw)  
- `UserService.update_user(user, current_user)` → crud.get_by_user_id(current_user.user_id), crud.update_user(update_data, cur_user)  
- `UserService.delete_user(current_user)` → crud.delete_user(user_id=current_user.user_id)  
- `UserService.register_re_password(user_id, user_pw)` → crud.get_by_user_id(user_id), crud.re_password_edit(user, user_pw)  
- `UserService.check_id(user_id)` → crud.get_by_user_id(user_id)  
- `UserService.login_user(user_id, user_pw)` → crud.get_by_user_id(user_id)  

**직렬화 추적 (User)**  
요청 body (UserCreate/UserUpdate/UserRePasswordRequest) → Pydantic 검증 → 서비스 인자 → repo는 dict 또는 ORM 객체 → 응답은 UserCreateResponse 등 Pydantic으로 직렬화.

---

### 3.2 Auth (인증 · 팀 · 이메일)

**라우터** `api/v1/endpoints/business_router/user/auth.py`

| 엔드포인트 | 요청 변수 | 응답 스키마 | 호출 |
|------------|-----------|-------------|------|
| POST /auth/checking_user_id | IdVerificationRequest (user_id) | UserIDCheckResponse | UserService.check_id(id_verification_form.user_id) |
| POST /auth/refresh | token (Depends oauth2_scheme) | RefreshAccessTokenResponse | JwtAuthService.refresh_access_token(token) |
| POST /auth/login | OAuth2PasswordRequestForm (username, password) | UserLoginResponse | UserService.login_user(username, password) |
| POST /auth/logout | token (Depends) | UserLogoutResponse | JwtAuthService.logout(token) |
| POST /auth/email | EmailRequest (type, email, user_id?) | EmailGenerateResponse | MailService.mail_generate(type, email, user_id) |
| POST /auth/email/verify | EmailVerification (code, email) | EmailVerificationResponse | MailService.match_email(code, email) |
| POST /auth/team | TeamGenerate (team_name), current_user | TeamGenerateResponse | TeamService.generate_team_code(team_name, current_user.user_id) |
| POST /auth/team/participation | TeamParticipate (team_code), current_user | TeamParticipateResponse | TeamService.participate_team_by_team_code(team_code, current_user.user_id) |
| POST /auth/first_email | FirstVerificationEmailRequest (email, code) | OnlyEmailMatchResponse | MailService.not_login_match_email(email, code) |
| POST /auth/generate_first_email | OnlyEmailRequest (email) | EmailGenerateResponse | MailService.not_login_generation_email(email) |

**JwtAuthService** (service/jwt/token_service.py)

- verify_token_and_get_user(token) → core.security.verify_access_token(token), user_crud.get_by_user_id(payload_dict.sub)  
- refresh_access_token(token) → jwt_redis.check_blacklist(token), user_crud.get_by_user_id, create_jwt_token → RefreshAccessTokenResponse  
- logout(token) → jwt_redis (토큰 블랙리스트 등)  

**TeamService 호출**

- generate_team_code(team_name, user_id) → core.security.generate_code_user_id, random_generate_code_user_id, crud.find_team_by_team_code, register_team, register_team_user, core.document_path.create_team_directory  
- participate_team_by_team_code(team_code, user_id) → crud.find_team_by_team_code, crud.register_team_user, create_user_directory  

**TeamCRUD** (team_repository.py): find_team_by_team_code, find_all_team_member, find_member_participate, get_leader_by_team_code, register_team, register_team_user.  
※ member_edit / quit_user 에서 쓰는 check_is_leader, delete_team_member, delete_user_from_team 는 현재 TeamCRUD에 없음 (구현 누락 가능).

**직렬화 추적 (Auth)**  
폼/JSON → EmailRequest, TeamGenerate, TeamParticipate 등 → 서비스 인자(문자열·bool 등) → Redis/DB/파일 시스템 → 응답 스키마(RefreshAccessTokenResponse, TeamGenerateResponse 등).

---

### 3.3 Document (문서)

**라우터** `api/v1/endpoints/business_router/document/document_router.py`

| 엔드포인트 | 요청 변수 | 응답 | 호출 |
|------------|-----------|------|------|
| POST /document/upload | team_id, approver_id, creator_id (query), file (File) | Document (ORM) | get_pending_upload_path(team_id, file.filename), Document/DocumentRelation 생성, run_extraction_pipeline(db, new_doc.id) |
| POST /document/approve/{document_id} | document_id (path, str) | {status, message} | 내부에서 doc_id=int(document_id), Document/Relation/ApproverPreference 조회·갱신 |
| GET /document/preference/{approver_id} | approver_id (path) | accumulated_data (JSON) | DB select ApproverPreference |
| PATCH /document/document/{document_id}/trash | document_id (path), user (Depends) | DocumentTrashResponse | DocumentService.move_to_trash(document_id, user.user_id) |
| PATCH /document/document/{document_id}/start-editing | document_id (path), user | {status, message} | DocumentService.start_editing(document_id, user.user_id) |
| PATCH /document/document/{document_id}/status | document_id (path), body: DocumentStatusUpdateRequest (status: pending\|approved), user | {status} | DocumentService.release_editing(document_id, user.user_id, body.status) |

**문서 관련 변수 (document_schema, 모델)**

- **Document** (모델): id, title, file_path, extension, status, extracted_data, register_date  
- **DocumentRelation** (모델): id, document_id, team_id, creator_id, approver_id  
- **DocumentTrashResponse**: status, document_id (str)  
- **DocumentStatusUpdateRequest**: status (Literal["pending","approved"])  
- **DocumentResponse** (스키마): id, title, file_path, extension, status, team_id, creator_id, approver_id, extracted_data, register_date  
- **DocumentCreate**: title, team_id, approver_id?  

**DocumentService → DocumentRepository / core**

- move_to_trash(document_id, user_id) → repo.check_document_writer(user_id, doc_id), repo.get_file_path_and_team_id(doc_id), Path(file_path).name, move_published_to_trash(team_id, user_id, file_name), repo.update_document_status(doc_id) → DocumentTrashResponse(document_id=document_id)  
- start_editing(document_id, user_id) → doc_id=int(document_id), repo.set_document_workflow_status(doc_id, "editing")  
- release_editing(document_id, user_id, new_status) → repo.set_document_workflow_status(doc_id, new_status)  
- parse_to_json_list(document_html) → repo.get_soup_object(html), repo.formal_parse(element)  

**DocumentRepository**: get_file_path_and_team_info(document_id), get_file_path_and_team_id(별칭), set_document_workflow_status(document_id, status), check_document_writer(user_id, document_id), update_document_status(document_id), get_soup_object(html_input), formal_parse(element)  

**core.document_path**: BASE_DIR, get_pending_upload_path(team_id, original_filename), create_team_directory(team_id, team_leader_id), create_user_directory(team_id, user_id), move_published_to_trash(team_id, user_id, file_name)  

**문서 업로드 파이프라인 (extraction)**  
- run_extraction_pipeline(db, doc_id) → select Document, _process_pdf_sync(file_path), TextProcessor.split_text, EmbeddingProvider.get_embeddings, VectorRepository.add_documents, doc.extracted_data/status 갱신, db.commit.  
- service/document/embedding_service: TextProcessor.split_text(text), EmbeddingProvider.get_embeddings(chunks).  
- service/document/vector_repo: VectorRepository.add_documents(doc_id, embeddings, chunks).  

**직렬화 추적 (Document)**  
경로 파라미터 document_id (str) → 서비스에서 doc_id (int)로 변환 후 repo까지 int 유지. 응답은 DocumentTrashResponse(document_id=str) 또는 ORM Document(자동 직렬화). body는 DocumentStatusUpdateRequest(status만).

---

### 3.4 Ban (밴 리스트)

**라우터** `api/v1/endpoints/business_router/user/ban.py`

| 엔드포인트 | 요청 변수 | 응답 | 호출 |
|------------|-----------|------|------|
| POST /ban/ban_word_list | CreateBanListRequest (ban_word_list, ban_context), current_user | BanGenerateResponse | BanService.create_ban_list(request, current_user) |
| PATCH /ban/ban_word_list | PatchBanListRequest (ban_word_list), current_user | BanWordUpdateResponse | BanService.update_ban_word(request, current_user) |
| POST /ban/ban_word_list/ban_word | InsertionBanWordRequest (ban_word_list, ban_context), current_user | BanInsertionResponse | BanService.insertion_ban_word(request, current_user) |

**스키마 변수 (ban_schema)**

- CreateBanListRequest: ban_word_list (List[str]), ban_context (str)  
- PatchBanListRequest: ban_word_list (List[str])  
- InsertionBanWordRequest: ban_word_list, ban_context  
- BanGenerateResponse: success, ban_list, ban_context, msg?  
- BanWordUpdateResponse: success, update_ban_word  
- BanInsertionResponse: success, ban_word_list  
- BanContextUpdateResponse: success, update_ban_context  

**BanService → BanRepository**

- create_ban_list → ban_repo.check_team_leader(user_id), create_banlist_word(ban_word_list, user_id), create_banlist_context(ban_context, user_id)  
- update_ban_word → check_team_leader, ban_repo.update_ban_word(approver_id, ban_word)  
- insertion_ban_word → check_team_leader, ban_repo.insert_ban_word(approver_id, new_words)  
- update_ban_context → check_team_leader, ban_repo.update_ban_context(approver_id, ban_context)  

**BanRepository**: check_team_leader(user_id), create_banlist_word(ban_word_list, user_id), create_banlist_context(ban_context, user_id), insert_ban_word(approver_id, new_words), update_ban_word(approver_id, ban_word), update_ban_context(approver_id, ban_context)  

**직렬화 추적 (Ban)**  
Request 스키마(ban_word_list, ban_context) → 서비스 → repo(approver_id=user.user_id, list/str) → BanWord/BanContext 모델 → 응답 스키마(success, ban_list 등).

---

### 3.5 Chatbot (챗봇)

**라우터** `api/v1/endpoints/business_router/chatbot/call.py`

| 엔드포인트 | 요청 변수 | 응답 | 호출 |
|------------|-----------|------|------|
| POST /chatbot/call | ChatbotRequest (query, document), current_user | ChatbotResponse | request_llm(query, document_service, document_html, user_id) |
| POST /chatbot/call/astream | ChatbotRequest, session_id? (Query), current_user | StreamingResponse | ChatBotService.astream_request_llm(session_id, query, document_html, user_id) |

**스키마 (chatbot_schema)**  
- ChatbotRequest: query, document (str)  
- ChatbotResponse: response (Any)  

**함수 호출**

- request_llm(query, document_service, document_html, user_id) → document_service.parse_to_json_list(document_html), httpx.post(chatbot_url, json=payload), llm_response_serialization(response_type, result_data) → ChatbotResponse(**result_data)  
- ChatBotService.astream_request_llm(session_id, query, document_html, user_id) → document_service.parse_to_json_list(document_html), repo.check_session_exists(thread_id), repo.generate_chat_session(...), httpx stream POST, repo.save_ai_chat_db, repo.update_chat_session_for_title  

**ChatbotRepository**: save_ai_chat_db(session_id, data, role), generate_chat_session(session_id, user_id, document_id, title), update_chat_session_for_title(session_id, title), check_session_exists(session_id)  

**직렬화 추적 (Chatbot)**  
ChatbotRequest (query, document) → parse_to_json_list(document) → json_document + query/document 외부 LLM 전달 → 응답 result_data → llm_response_serialization → ChatbotResponse. 스트리밍은 SSE로 line 단위 전달.

---

## 4. 공통·코어 변수

**core.config.settings**  
- API_V1_STR, MEDIA_DIR, DOCUMENT_BASE_DIR, LOG_DIR, SERVER_URL 등 (필요 시 config 참고)  

**core.document_path**  
- BASE_DIR (Path), get_pending_upload_path 반환 (Path, str), move_published_to_trash 인자 team_id, user_id, file_name  

**core.security**  
- hash_password, verify_password, create_jwt_token, verify_access_token, generate_code_user_id, random_generate_code_user_id  

**core.exceptions**  
- BaseCustomException, UserNotFound, InvalidPassword, TeamNotFound, DocumentPathError, NotMatchTeamLeader 등 (직렬화는 보통 message/status_code).  

**schemas.schema_base**  
- ResponseStatus (SUCCESS, FALSE, ERROR), BaseResponse, PaginationResponse  

**모델 (models.py) 공통**  
- User: id, user_id, hashed_pw, nickname, last_name, first_name, email, register_date  
- Team: team_id, team_name, register_date  
- UserTeam: team_id, user_id, leader  
- Document: id, title, file_path, extension, status, extracted_data, register_date  
- DocumentRelation: id, document_id, team_id, creator_id, approver_id  
- ApproverPreference: id, approver_id, accumulated_data, total_approved_count, last_updated  
- BanWord: approver_id, ban_word_list  
- BanContext: approver_id, ban_context  
- ChatbotSession: id, user_id, doucment_id, title, created_at, updated_at  
- ChatMessage: id, session_id, role, raw_content, created_at  

---

## 5. 함수 호출 관계 요약 (라우터 → 서비스 → 리포/코어)

```
[User]
  create_user     → UserService.create_user           → UserCRUD.get_by_user_id, set_user
  update_user     → UserService.update_user           → UserCRUD.get_by_user_id, update_user
  delete_user     → UserService.delete_user           → UserCRUD.delete_user
  re_password     → UserService.register_re_password  → UserCRUD.get_by_user_id, re_password_edit

[Auth]
  check_user_id   → UserService.check_id               → UserCRUD.get_by_user_id
  login_user      → UserService.login_user            → UserCRUD.get_by_user_id, create_jwt_token
  refresh_access_token → JwtAuthService.refresh_access_token → JwtRepository.check_blacklist, UserCRUD.get_by_user_id, create_jwt_token
  logout_user     → JwtAuthService.logout             → JwtRepository
  generate_team  → TeamService.generate_team_code    → TeamCRUD.find_team_by_team_code, register_team, register_team_user, create_team_directory
  participate_team → TeamService.participate_team_by_team_code → TeamCRUD.find_team_by_team_code, register_team_user, create_user_directory
  request_email   → MailService.mail_generate
  verify_email    → MailService.match_email

[Document]
  upload          → get_pending_upload_path, Document/Relation 생성, run_extraction_pipeline
  approve         → (라우터 내부 DB 직접) select Document/Relation/ApproverPreference, commit
  move_to_trash   → DocumentService.move_to_trash    → repo.check_document_writer, get_file_path_and_team_id, move_published_to_trash, update_document_status
  start_editing   → DocumentService.start_editing   → repo.set_document_workflow_status
  release_editing_status → DocumentService.release_editing → repo.set_document_workflow_status

[Ban]
  create_ban_list_word  → BanService.create_ban_list   → BanRepository.check_team_leader, create_banlist_word, create_banlist_context
  patch_ban_list_word    → BanService.update_ban_word   → BanRepository.check_team_leader, update_ban_word
  insertion_ban_word     → BanService.insertion_ban_word → BanRepository.check_team_leader, insert_ban_word

[Chatbot]
  call_llm        → request_llm                       → DocumentService.parse_to_json_list, httpx.post, llm_response_serialization
  call_llm_astream → ChatBotService.astream_request_llm → DocumentService.parse_to_json_list, ChatbotRepository.check_session_exists, generate_chat_session, save_ai_chat_db, update_chat_session_for_title
```

---

## 6. 직렬화 추적 체크리스트 (기준 잡을 때)

| 구간 | 확인 포인트 |
|------|--------------|
| 요청 → 라우터 | body/query/path가 어떤 Pydantic 스키마로 검증되는지 |
| 라우터 → 서비스 | 스키마.필드 vs 서비스 인자명·타입 일치 여부 |
| 서비스 → repo | 인자 타입(int/str/dict), 모델 필드명과 일치 여부 |
| repo → DB/외부 | 모델 컬럼명, JSON 필드 구조 |
| 서비스 → 응답 | 반환값이 response_model/스키마와 호환되는지 (필드명, 타입) |
| 예외 | BaseCustomException 등 메시지/status_code가 클라이언트에 어떻게 노출되는지 |

이 문서를 **변수 정리**, **함수 호출 관계**, **직렬화 추적** 기준으로 활용하시면 됩니다.
