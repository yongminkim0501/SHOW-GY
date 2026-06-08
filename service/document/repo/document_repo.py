import uuid
from pathlib import Path
from sqlalchemy import select, delete, and_, or_, update, desc, func, text
from sqlalchemy.orm import aliased
from bs4 import BeautifulSoup

from core.logger import logger
from models import Document, DocumentRelation, RecentDocument, AllTrashDocument, UserTeam, ApproverPreference, DocumentProfile, PDFDocumentMetaData, Team, User
from schemas import DocumentDataSchema

class DocumentRepository:
    def __init__(self, db):
        self.db = db

    # ─── Schema migration ─────────────────────────────────────────
    async def _ensure_is_archived_column(self):
        """기존 환경에서 document.is_archived 컬럼이 없으면 ALTER로 추가.
        sqlite/mariadb 호환 — IF NOT EXISTS는 sqlite에서 지원, mariadb는 정보 스키마로 체크 필요.
        간단히: ALTER 시도 후 OperationalError swallow."""
        try:
            await self.db.execute(text("ALTER TABLE document ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT 0"))
            await self.db.commit()
        except Exception:
            # 이미 컬럼이 있는 정상 케이스
            await self.db.rollback()

    # ─── Source family / 작업본 재사용 (모델 B) ────────────────────
    async def get_source_root_id(self, document_id: int) -> int:
        """문서가 작업본이면 source_document_id를, 원본이면 자기 id를 반환.
        체인을 한 단계만 따라간다 — source 자체에 source가 있는 경우는 없다고 가정 (start-editing 정책)."""
        stmt = select(Document.source_document_id).where(Document.id == document_id)
        result = await self.db.execute(stmt)
        src = result.scalars().first()
        return int(src) if src else int(document_id)

    async def get_family_doc_ids(self, root_id: int) -> list[int]:
        """원본 + 모든 자식 작업본 doc_id 리스트."""
        stmt = select(Document.id).where(
            or_(Document.id == root_id, Document.source_document_id == root_id)
        )
        result = await self.db.execute(stmt)
        return [int(r) for r in result.scalars().all()]

    async def find_active_draft(self, source_id: int, user_id: str) -> Document | None:
        """(source, user) 의 살아있는 작업본 — pending/editing/rejected 중 가장 최근 1개.
        approved 는 작업본 아님 (확정본), submitted 는 검토 대기 중이라 재편집 막을 수도 있는데
        여기선 사용자가 다시 편집할 수 있게 포함."""
        stmt = (
            select(Document)
            .join(DocumentRelation, DocumentRelation.document_id == Document.id)
            .where(
                Document.source_document_id == source_id,
                DocumentRelation.creator_id == user_id,
                Document.is_delete == False,
                Document.is_archived == False,
                Document.status.in_(["pending", "editing", "rejected"]),
            )
            .order_by(desc(Document.register_date))
            .limit(1)
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def archive_other_approved(self, source_id: int, keep_doc_id: int) -> int:
        """같은 source의 기존 활성 승인본을 archived 처리. keep_doc_id는 새로 승인된 활성본."""
        stmt = (
            update(Document)
            .where(
                Document.source_document_id == source_id,
                Document.status == "approved",
                Document.id != keep_doc_id,
                Document.is_archived == False,
            )
            .values(is_archived=True)
        )
        result = await self.db.execute(stmt)
        return int(result.rowcount or 0)

    # ─── List queries (라이브러리 / 휴지통 / 최근) ──────────────────
    async def get_all_document_list(self, user_id: str):
        try:
            LeaderUser = aliased(UserTeam)
            LeaderProfile = aliased(User)
            stmt = (
                select(
                    Document.id,
                    Document.title,
                    Document.file_path,
                    Document.status,
                    Document.reject_reason,
                    func.coalesce(RecentDocument.accessed_at, Document.register_date).label("access_at"),
                    DocumentRelation.team_id,
                    # 팀명/팀장은 raw 컬럼 값 그대로 — Team.team_name, User.nickname
                    Team.team_name.label("team_name"),
                    LeaderProfile.nickname.label("leader_name"),
                )
                .join(DocumentRelation, DocumentRelation.document_id == Document.id)
                .outerjoin(
                    RecentDocument,
                    (RecentDocument.document_id == Document.id) & (RecentDocument.user_id == user_id),
                )
                .join(LeaderUser, (LeaderUser.team_id == DocumentRelation.team_id) & (LeaderUser.leader == True))
                .outerjoin(LeaderProfile, LeaderProfile.user_id == LeaderUser.user_id)
                .outerjoin(Team, Team.team_id == DocumentRelation.team_id)
                .where(
                    and_(
                        DocumentRelation.creator_id == user_id,
                        Document.is_delete == False,
                    )
                )
                # 최신 문서가 위로 — 최근 접근(없으면 등록일) 기준 내림차순
                .order_by(func.coalesce(RecentDocument.accessed_at, Document.register_date).desc())
            )

            result = await self.db.execute(stmt)
            rows = result.mappings().all()  # dict 형태처럼 접근 가능하게 변환

            # 2. 리스트 컴프리헨션을 사용하여 스키마로 변환
            return [
                DocumentDataSchema(
                    id=row["id"],
                    title=row["title"],
                    file_path=row["file_path"],
                    status=row.get("status"),
                    reject_reason=row.get("reject_reason"),
                    team_id=row["team_id"],
                    team_name=row.get("team_name"),
                    team_leader=row["leader_name"],
                    access_at=row["access_at"]
                )
                for row in rows
            ]
        except Exception:
            raise

    async def delete_document_in_trash(self, user_id: str, list_document_id: list[str]):
        try:
            int_ids = [int(doc_id) for doc_id in list_document_id]

            # 1. 삭제 대상 파일 경로 조회
            stmt_select = select(Document.file_path).where(Document.id.in_(int_ids))
            result = await self.db.execute(stmt_select)
            file_paths = [p for p in result.scalars().all() if p]

            # 2. 파일 먼저 삭제 — 한 개라도 실패하면 DB 삭제 진행하지 않음
            #    (파일-DB 불일치 = 고아 파일/접근 불가 row 방지)
            failures: list[tuple[str, str]] = []
            for f_path in file_paths:
                file_to_delete = Path(f_path)
                if not file_to_delete.exists():
                    # 이미 없는 건 정상으로 간주 (idempotent)
                    continue
                try:
                    file_to_delete.unlink()
                except Exception as unlink_err:
                    failures.append((f_path, f"{type(unlink_err).__name__}: {unlink_err}"))

            if failures:
                # 일부 파일 삭제 실패 → DB 변경 없이 중단
                from core.exceptions import InternalServerError
                detail = "; ".join(f"{p} ({err})" for p, err in failures)
                raise InternalServerError(
                    detail=f"휴지통 파일 삭제 실패 (DB 변경 안 함): {detail}"
                )

            # 3. 모든 파일 삭제 성공 → DB 삭제
            stmt_trash = delete(AllTrashDocument).where(
                (AllTrashDocument.document_id.in_(int_ids)) & (AllTrashDocument.user_id == user_id)
            )
            stmt_relation = delete(DocumentRelation).where(
                (DocumentRelation.document_id.in_(int_ids)) & (DocumentRelation.creator_id == user_id)
            )
            stmt_recent = delete(RecentDocument).where(
                (RecentDocument.document_id.in_(int_ids)) & (RecentDocument.user_id == user_id)
            )
            # 연관 메타/프로파일 정리 (FK 미설정이라 명시적으로 삭제)
            stmt_profile = delete(DocumentProfile).where(DocumentProfile.document_id.in_(int_ids))
            stmt_metadata = delete(PDFDocumentMetaData).where(PDFDocumentMetaData.document_id.in_(int_ids))
            # 복사본의 source_document_id가 dangling reference가 되지 않도록 NULL 처리
            stmt_unlink_copies = (
                update(Document)
                .where(Document.source_document_id.in_(int_ids))
                .values(source_document_id=None)
            )
            stmt_document = delete(Document).where(Document.id.in_(int_ids))

            # 자식 row 먼저, 그 다음 본체 순서로 실행 (FK 없어도 일관성 유지)
            await self.db.execute(stmt_trash)
            await self.db.execute(stmt_relation)
            await self.db.execute(stmt_recent)
            await self.db.execute(stmt_profile)
            await self.db.execute(stmt_metadata)
            await self.db.execute(stmt_unlink_copies)
            await self.db.execute(stmt_document)
            await self.db.commit()
            return True

        except Exception as e:
            await self.db.rollback()
            raise e

    async def update_document_path(self, document_id: int, new_path: str):
        stmt = (
            update(Document)
            .where(Document.id == document_id)
            .values(file_path=new_path)
        )
        await self.db.execute(stmt)
        await self.db.commit()

    async def register_trash_document(self, user_id : str, document_id: int):
        try:
            trash = AllTrashDocument(
                user_id = user_id,
                document_id = document_id
            )
            self.db.add(trash)

            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def move_to_trash_atomic(self, user_id: str, document_id: int, new_path: str) -> None:
        """휴지통 이동을 단일 트랜잭션으로 처리.
        - file_path 갱신, AllTrashDocument 등록, is_delete=True
        - 중간 실패 시 모두 롤백되어 부분 상태가 남지 않음.
        """
        try:
            stmt_path = (
                update(Document)
                .where(Document.id == document_id)
                .values(file_path=new_path, is_delete=True)
            )
            await self.db.execute(stmt_path)
            self.db.add(AllTrashDocument(user_id=user_id, document_id=document_id))
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def restore_from_trash_atomic(self, user_id: str, document_id: int, new_path: str) -> None:
        """휴지통 복원을 단일 트랜잭션으로 처리.
        - file_path 갱신(trash → drafts), is_delete=False, AllTrashDocument 제거
        """
        try:
            stmt_doc = (
                update(Document)
                .where(Document.id == document_id)
                .values(is_delete=False, file_path=new_path)
            )
            stmt_trash = delete(AllTrashDocument).where(
                (AllTrashDocument.document_id == document_id)
                & (AllTrashDocument.user_id == user_id)
            )
            await self.db.execute(stmt_doc)
            await self.db.execute(stmt_trash)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def get_trash_file_path(self, user_id: str) -> list[DocumentDataSchema]:
        try:
            LeaderUser = aliased(UserTeam)

            stmt = (
                select(
                    Document.id,
                    Document.title,
                    Document.file_path,
                    DocumentRelation.team_id,
                    Team.team_name.label("team_name"),
                    LeaderUser.user_id.label("team_leader"),
                    func.coalesce(RecentDocument.accessed_at, Document.register_date).label("access_at")
                )
                .join(
                    AllTrashDocument,
                    AllTrashDocument.document_id == Document.id
                )
                .join(
                    DocumentRelation,
                    DocumentRelation.document_id == Document.id
                )
                .outerjoin(
                    RecentDocument,
                    (RecentDocument.document_id == Document.id) & (RecentDocument.user_id == user_id)
                )
                .join(
                    LeaderUser,
                    (LeaderUser.team_id == DocumentRelation.team_id) & (LeaderUser.leader == True)
                )
                .outerjoin(Team, Team.team_id == DocumentRelation.team_id)
                .where(
                    and_(
                        AllTrashDocument.user_id == user_id,
                        DocumentRelation.creator_id == user_id,
                    )
                )
            )

            result = await self.db.execute(stmt)
            rows = result.mappings().all()

            return [
                DocumentDataSchema(
                    id=row["id"],
                    title=row["title"],
                    file_path=row["file_path"],
                    team_id=row["team_id"],
                    team_name=row.get("team_name"),
                    team_leader=row["team_leader"],
                    access_at=row["access_at"]
                )
                for row in rows
            ]

        except Exception as e:
            logger.exception("trash list 조회 실패")
            raise

    async def get_recent_list_by_user_id(self, user_id: str) -> list[DocumentDataSchema]:
        """
        최신 문서함 목록 조회 (팀 정보 및 리더 정보 포함).
        team_name(팀 표시명)과 리더의 nickname을 함께 반환한다 — get_all_document_list와 동일한 표시 정책.
        """
        try:
            LeaderUser = aliased(UserTeam)
            LeaderProfile = aliased(User)

            stmt = (
                select(
                    Document.id,
                    Document.title,
                    Document.file_path,
                    DocumentRelation.team_id,
                    Team.team_name.label("team_name"),
                    LeaderProfile.nickname.label("team_leader"),
                    func.coalesce(RecentDocument.accessed_at, Document.register_date).label("access_at")
                )
                .join(
                    Document,
                    Document.id == RecentDocument.document_id
                )
                .join(
                    DocumentRelation,
                    DocumentRelation.document_id == Document.id
                )
                .join(
                    LeaderUser,
                    (LeaderUser.team_id == DocumentRelation.team_id) & (LeaderUser.leader == True)
                )
                .outerjoin(LeaderProfile, LeaderProfile.user_id == LeaderUser.user_id)
                .outerjoin(Team, Team.team_id == DocumentRelation.team_id)
                .where(
                    and_(
                        RecentDocument.user_id == user_id,
                        DocumentRelation.creator_id == user_id,
                    )
                )
                .order_by(desc(RecentDocument.accessed_at))
                .limit(10)
            )

            result = await self.db.execute(stmt)
            rows = result.mappings().all()

            return [
                DocumentDataSchema(
                    id=row["id"],
                    title=row["title"],
                    file_path=row["file_path"],
                    team_id=row["team_id"],
                    team_name=row.get("team_name"),
                    team_leader=row["team_leader"],
                    access_at=row["access_at"]
                )
                for row in rows
            ]

        except Exception as e:
            logger.exception("get_recent_list 실패")
            raise

    # ─── 단건 조회 / Document CRUD ──────────────────────────────────
    async def get_file_path_and_team_info(self, document_id: int):
        try:
            stmt = (
                select(
                    Document.file_path,
                    Document.title,
                    DocumentRelation.team_id,
                    DocumentRelation.creator_id
                )
                .join(DocumentRelation, Document.id == DocumentRelation.document_id)
                .where(Document.id == document_id)
            )

            result = await self.db.execute(stmt)
            row = result.first()

            if not row:
                return None

            return row.file_path, row.team_id

        except Exception as e:
            logger.exception("조회 중 오류 발생")
            raise

    get_file_path_and_team_id = get_file_path_and_team_info  # 별칭

    async def get_document_by_id(self, document_id: int):
        """Document 단건 조회."""
        stmt = select(Document).where(Document.id == document_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def create_copy_document(self, title: str, file_path: str, extension: str,
                                    extracted_data=None, source_document_id: int = None):
        """복사본 Document 레코드 생성."""
        copy_doc = Document(
            title=title,
            file_path=file_path,
            extension=extension,
            status="editing",
            extracted_data=extracted_data,
            source_document_id=source_document_id,
        )
        self.db.add(copy_doc)
        await self.db.commit()
        await self.db.refresh(copy_doc)
        return copy_doc

    async def create_document_relation(self, document_id: int, team_id: str, creator_id: str,
                                        approver_id: str = None):
        """DocumentRelation 레코드 생성."""
        relation = DocumentRelation(
            document_id=document_id,
            team_id=team_id,
            creator_id=creator_id,
            approver_id=approver_id,
        )
        self.db.add(relation)
        await self.db.commit()

    async def set_document_workflow_status(self, document_id: int, status: str) -> None:
        """문서 workflow status 업데이트 (editing, pending, approved 등)."""
        stmt = update(Document).where(Document.id == document_id).values(status=status)
        await self.db.execute(stmt)
        await self.db.commit()

    # ─── Access 권한 체크 ──────────────────────────────────────────
    async def check_document_writer(self, user_id: str, document_id: int) -> bool:
        try:
            stmt = (
                select(DocumentRelation)
                .where(
                    and_(
                        DocumentRelation.document_id == document_id,
                        DocumentRelation.creator_id == user_id
                    )
                )
            )
            result = await self.db.execute(stmt)
            return result.scalars().first() is not None
        except Exception:
            raise

    async def check_document_access(self, user_id: str, document_id: int) -> bool:
        """문서 접근 권한 검증.

        모델 B 권한 정책:
          - creator(작성자) 본인 → 모든 자기 문서 접근
          - approver(팀장) 본인 → 자기가 승인 권한 가진 모든 문서 접근 (작업본 검토 포함)
          - 같은 팀의 다른 멤버 → 다음 문서만 접근:
              · 원본 (source_document_id IS NULL)
              · 승인본 (status='approved', is_archived 여부 무관 — 이력 포함)
            → pending / editing / submitted / rejected 작업본은 다른 팀원에게 비공개
          - 휴지통(is_delete=True) 문서는 접근 불가
        """
        stmt = (
            select(
                DocumentRelation.creator_id,
                DocumentRelation.approver_id,
                DocumentRelation.team_id,
                Document.status,
                Document.source_document_id,
            )
            .join(Document, Document.id == DocumentRelation.document_id)
            .where(
                and_(
                    DocumentRelation.document_id == document_id,
                    Document.is_delete == False,
                )
            )
        )
        result = await self.db.execute(stmt)
        row = result.first()
        if not row:
            return False
        creator_id, approver_id, team_id, doc_status, source_id = row

        if user_id == creator_id or user_id == approver_id:
            return True

        team_stmt = select(UserTeam).where(
            and_(UserTeam.team_id == team_id, UserTeam.user_id == user_id)
        )
        team_result = await self.db.execute(team_stmt)
        if team_result.scalars().first() is None:
            return False

        # 같은 팀이라도 작업본은 비공개 — 원본/승인본만 허용
        if source_id is None:
            return True
        if doc_status == "approved":
            return True
        return False

    async def check_team_membership(self, user_id: str, team_id: str) -> bool:
        """사용자가 해당 팀의 멤버인지 확인."""
        stmt = select(UserTeam).where(
            and_(UserTeam.team_id == team_id, UserTeam.user_id == user_id)
        )
        result = await self.db.execute(stmt)
        return result.scalars().first() is not None

    async def update_document_status(self, document_id: int) -> None:
        """문서 휴지통 이동 시 is_delete 플래그 설정."""
        try:
            stmt = (
                update(Document)
                .where(Document.id == document_id)
                .values(is_delete=True)
            )
            await self.db.execute(stmt)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    # ─── Approver / Preference 조회 ────────────────────────────────
    async def get_approver_id_by_document(self, document_id: int) -> str | None:
        """document_id로 DocumentRelation.approver_id 조회."""
        stmt = select(DocumentRelation.approver_id).where(
            DocumentRelation.document_id == document_id
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_approver_preference(self, approver_id: str) -> dict | None:
        """승인자의 누적 스타일 데이터 조회."""
        stmt = select(ApproverPreference.accumulated_data).where(
            ApproverPreference.approver_id == approver_id
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def restore_document_from_trash(self, user_id: str, document_id: int) -> None:
        """휴지통에서 문서 복구 (is_delete=False, AllTrashDocument 레코드 제거)."""
        try:
            stmt_doc = (
                update(Document)
                .where(Document.id == document_id)
                .values(is_delete=False)
            )
            stmt_trash = delete(AllTrashDocument).where(
                (AllTrashDocument.document_id == document_id)
                & (AllTrashDocument.user_id == user_id)
            )
            await self.db.execute(stmt_doc)
            await self.db.execute(stmt_trash)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    # ─── HTML 파서 헬퍼 (BeautifulSoup) ────────────────────────────
    async def get_soup_object(self, html_input):
        soup = BeautifulSoup(html_input, "html.parser")
        element = soup.find('div', class_="ql-editor") or soup.body or soup
        return element

    async def formal_parse(self, element):
        blocks = []

        # BeautifulSoup 객체 자체인 경우 body나 div를 찾아 진입
        if hasattr(element, 'contents'):
            for child in element.children:
                # 1. 태그가 아닌 NavigableString(텍스트)은 무시하거나 처리
                if child.name is None:
                    continue

                # 2. 리스트(ul, ol)인 경우 -> 자식들을 재귀적으로 쪼갬
                if child.name in ['ul', 'ol']:
                    blocks.append({
                        "id": f"node_{uuid.uuid4().hex[:8]}",
                        "type": child.name,
                        "children": self.formal_parse(child) # 리스트 내부 li들을 쪼개러 들어감
                    })

                # 3. 일반 블록(p, h1, li 등)인 경우
                else:
                    # 내부의 텍스트와 인라인 태그만 추출 (자식 ul/ol은 제외)
                    # li 안에 또 ul이 있는 '중첩 리스트' 대응 로직
                    inner_content = ""
                    sub_blocks = []

                    for grandchild in child.contents:
                        if getattr(grandchild, 'name', None) in ['ul', 'ol']:
                            sub_blocks = self.formal_parse(grandchild)
                        else:
                            inner_content += str(grandchild)

                    block = {
                        "id": f"node_{uuid.uuid4().hex[:8]}",
                        "type": child.name,
                        "content": inner_content.strip()
                    }
                    if sub_blocks:
                        block["children"] = sub_blocks

                    blocks.append(block)

        return blocks if blocks else None

    # ── DocumentProfile CRUD ──

    # ─── Document Profile / 승인본 목록 ───────────────────────────
    async def save_document_profile(self, document_id: int, profile_data: dict, version: str = None):
        """문서 프로파일 저장 (upsert)."""
        stmt = select(DocumentProfile).where(DocumentProfile.document_id == document_id)
        result = await self.db.execute(stmt)
        existing = result.scalars().first()

        if existing:
            existing.profile_data = profile_data
            existing.version = version
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(existing, "profile_data")
        else:
            profile = DocumentProfile(
                document_id=document_id,
                profile_data=profile_data,
                version=version,
            )
            self.db.add(profile)

        await self.db.commit()

    async def get_document_profile(self, document_id: int) -> dict | None:
        """문서 프로파일 조회 (profile_data만)."""
        stmt = select(DocumentProfile.profile_data).where(
            DocumentProfile.document_id == document_id
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_document_profile_row(self, document_id: int) -> DocumentProfile | None:
        """문서 프로파일 레코드 전체 조회 (복사 시 version 포함 필요)."""
        stmt = select(DocumentProfile).where(DocumentProfile.document_id == document_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_document_relation(self, document_id: int) -> DocumentRelation | None:
        """DocumentRelation 단건 조회 (approver_id 상속용)."""
        stmt = select(DocumentRelation).where(DocumentRelation.document_id == document_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    # ── 승인 문서 조회 ──

    async def get_approved_documents_by_team(self, team_id: str, include_archived: bool = False):
        """팀 기준 승인된 문서 목록 (최신순). 기본은 활성 승인본만 (모델 B)."""
        conditions = [
            DocumentRelation.team_id == team_id,
            Document.status == "approved",
            Document.is_delete == False,
        ]
        if not include_archived:
            conditions.append(Document.is_archived == False)
        stmt = (
            select(
                Document.id,
                Document.title,
                Document.register_date,
                Document.is_archived,
                DocumentRelation.approver_id,
            )
            .join(DocumentRelation, DocumentRelation.document_id == Document.id)
            .where(and_(*conditions))
            .order_by(desc(Document.register_date))
        )
        result = await self.db.execute(stmt)
        return result.mappings().all()

    async def get_latest_approved_document(self, team_id: str):
        """팀에서 가장 최근 활성 승인본 1건 (모델 B — archived 제외)."""
        stmt = (
            select(
                Document.id,
                Document.title,
                Document.register_date,
                DocumentRelation.approver_id,
            )
            .join(DocumentRelation, DocumentRelation.document_id == Document.id)
            .where(
                and_(
                    DocumentRelation.team_id == team_id,
                    Document.status == "approved",
                    Document.is_archived == False,
                    Document.is_delete == False,
                )
            )
            .order_by(desc(Document.register_date))
            .limit(1)
        )
        result = await self.db.execute(stmt)
        return result.mappings().first()

    async def get_team_id_by_document(self, document_id: int) -> str | None:
        """document_id로 team_id 조회."""
        stmt = select(DocumentRelation.team_id).where(
            DocumentRelation.document_id == document_id
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()