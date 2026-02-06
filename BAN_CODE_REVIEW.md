# Ban 관련 코드 점검 보고서

구현 변경 없이 Ban(밴 단어/컨텍스트) 관련 코드만 점검한 결과입니다.

---

## 1. 모델 (models.py)

### 1.1 BanWord, BanContext
- **BanWord**: `approver_id` PK, `ban_word_list` JSON (리스트)
- **BanContext**: `approver_id` PK, `ban_context` JSON

**이슈**
- **PK + nullable**: `approver_id`가 `primary_key=True, nullable=True`로 되어 있음. PK에 null을 허용하는 설계는 일반적이지 않고, DB에 따라 문제가 될 수 있음. (실제로 null을 넣는 코드가 없다면 동작은 할 수 있음.)
- **BanContext.ban_context**: 컬럼 타입은 JSON인데, 스키마·서비스에서는 `str`로 주고받음. 문자열을 JSON 컬럼에 저장하는 것은 가능하나, 나중에 “context”를 리스트/객체로 확장할 계획이 있다면 스키마와 모델 타입을 맞추는 편이 좋음.

---

## 2. Repository (ban_repo.py)

### 2.1 create_banlist_word / create_banlist_context
- 실패 시 `DatabaseIntegrityError`로 변환 후 raise → 적절함.
- **동작**: 항상 INSERT. `approver_id`가 PK이므로 **같은 approver_id로 두 번째 호출 시 IntegrityError(409)** 발생. 즉 “생성”은 approver당 최초 1회만 성공하는 구조. 기존 데이터가 있는데 다시 “생성” API를 호출하면 실패한다는 점을 API/서비스 레벨에서 고려할 필요 있음 (재생성/덮어쓰기 정책).

### 2.2 insert_ban_word
- 기존 레코드 있으면 리스트에 단어 추가 후 commit, 없으면 새 BanWord 생성 후 commit.  
- **반환**: 항상 `record` 반환. 문제 없음.

### 2.3 update_ban_word (버그)
- **기존 레코드가 있을 때**: `record.ban_word_list = ban_word` 후 commit/refresh 하고 `return record` → 정상.
- **기존 레코드가 없을 때**: 새 `BanWord`를 add하고 commit 하지만, **refresh나 return을 하지 않음**.  
  - 함수는 `return`이 없어 **`None`을 반환**.
  - 서비스에서 `updated_data = await self.ban_repo.update_ban_word(...)` 후 `updated_data.ban_word_list`를 참조하면 **AttributeError** 발생.

**권장**: `else` 분기에서도 `await self.db.refresh(update_db_ban_word)` 후 `return update_db_ban_word` 하도록 수정 필요.

### 2.4 update_ban_context
- 기존 레코드 있으면 갱신, 없으면 새로 생성 후 commit/refresh 하고 반환.  
- 반환값 처리 일관됨. 다만 **이 메서드를 호출하는 API 엔드포인트가 없음** (아래 4.2 참고).

### 2.5 check_team_leader
- `UserTeam`에서 해당 `user_id`이면서 `leader == True`인 행 1건 반환.  
- 반환 타입은 “객체 또는 None”. 서비스에서 `if await self.ban_repo.check_team_leader(...):`로 사용하므로 의도에 맞음.

---

## 3. Service (ban_service.py)

### 3.1 create_ban_list
- 팀장 여부 확인 후, `ban_word_list` / `ban_context` 각각 비어 있지 않으면 create 호출.
- **반환**: `BanGenerateResponse(success=True, ban_list=..., ban_context=...)`.  
  - 빈 리스트/빈 문자열도 그대로 반환. 문제 없음.
- **예외**: 팀장이 아니면 `raise NotMatchTeamLeader()` → 이전 점검에서 수정된 상태라 일관됨.

### 3.2 insertion_ban_word
- 팀장 확인 후 `insert_ban_word` 호출, 응답으로 `ban_word_list` 반환.  
- **문제**: `InsertionBanWordRequest`에 `ban_context` 필드가 있는데, 이 메서드에서는 **전혀 사용하지 않음**. 스키마와 실제 사용이 불일치.

### 3.3 update_ban_word
- 팀장 확인 후 repo `update_ban_word` 호출.  
- **위 2.3 버그** 때문에, 해당 approver에 BanWord 레코드가 없을 때 서비스에서 `updated_data.ban_word_list` 접근 시 **AttributeError** 발생 가능.

### 3.4 update_ban_context
- 팀장 확인 후 repo `update_ban_context` 호출.  
- 서비스 메서드 자체는 정상이나, **이를 호출하는 라우터가 없음** (밴 API에 “context만 수정”하는 엔드포인트 없음).

---

## 4. API (ban.py)

### 4.1 있는 엔드포인트
- `POST /ban/ban_word_list`: 밴 리스트 최초 생성 (단어 리스트 + context 한 번에).
- `PATCH /ban/ban_word_list`: 밴 단어 리스트 전체 교체.
- `POST /ban/ban_word_list/ban_word`: 기존 리스트에 단어 추가.

### 4.2 없는 엔드포인트
- **밴 context만 수정하는 API 없음**: `BanService.update_ban_context`에 대응하는 PATCH(또는 PUT)가 없음. context만 바꾸려면 현재 구조로는 불가.
- **밴 리스트/context 조회**: GET (예: `/ban/ban_word_list` 또는 `/ban/context`) 없음. 프론트에서 “현재 밴 단어/컨텍스트”를 불러오는 경로가 필요하면 추가 검토 필요.
- **밴 리스트 삭제/초기화**: DELETE 또는 “빈 리스트로 초기화” 같은 엔드포인트 없음. 필요 여부는 요구사항에 따라 결정.

---

## 5. 스키마 (ban_schema.py)

### 5.1 타입
- `BanGenerateResponse.ban_context`: `str`.  
- `CreateBanListRequest.ban_context`: `str`.  
- `BanContextUpdateResponse.update_ban_context`: `str`.  
- 모델 `BanContext.ban_context`는 JSON 컬럼이지만 문자열 저장 가능.  
- **InsertionBanWordRequest**: `ban_word_list`, `ban_context` 둘 다 있으나, API에서 **ban_context는 미사용**.  
  - “단어만 추가”가 목적이면 `ban_context`는 제거하거나 optional로 두고, 사용처와 맞추는 것이 좋음.

### 5.2 응답 모델
- `BanWordUpdateResponse.update_ban_word`: `List[str]`.  
- repo가 `None`을 반환하는 경우(위 2.3)를 고려하면, 서비스/스키마 단에서 None 처리나 repo 수정이 필요.

---

## 6. 정리 표

| 구분 | 항목 | 상태 |
|------|------|------|
| 버그 | ban_repo.update_ban_word – 레코드 없을 때 None 반환 → 서비스에서 AttributeError | 수정 필요 |
| 누락 | update_ban_context 호출 API 없음 (context만 수정 불가) | 엔드포인트 추가 검토 |
| 불일치 | InsertionBanWordRequest.ban_context 미사용 | 스키마 정리 또는 사용처 추가 |
| 설계 | create_ban_list – 동일 approver 재호출 시 409 | “최초 1회만” 문서화 또는 upsert 검토 |
| 설계 | BanWord/BanContext PK + nullable=True | 필요 시 PK 정리 또는 nullable=False 검토 |
| 선택 | 밴 조회(GET) / 삭제·초기화(DELETE) | 요구사항에 따라 추가 검토 |

---

## 7. 요약

- **즉시 손봐야 할 부분**: `ban_repo.update_ban_word`에서 기존 레코드가 없을 때도 refresh 후 해당 레코드를 반환하도록 수정.  
- **기능 보완**: context만 수정하려면 `update_ban_context`를 호출하는 API 추가 필요.  
- **일관성**: `InsertionBanWordRequest`의 `ban_context` 사용 여부 결정 후 스키마 또는 서비스 정리.  
- **모델/스키마**: PK nullable, JSON vs str 타입은 향후 확장 시 한 번 더 정리하는 것을 권장.

위 내용만 반영해도 Ban 관련 동작과 API 일관성이 크게 나아집니다.
