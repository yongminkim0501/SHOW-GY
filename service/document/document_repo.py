import os
import uuid
from pathlib import Path
from sqlalchemy import select, delete, and_, update, desc, cast, func
from sqlalchemy.types import Integer
from sqlalchemy.orm import aliased
from bs4 import BeautifulSoup

from models import Document, DocumentRelation, RecentDocument, AllTrashDocument, UserTeam
from schemas import DocumentDataSchema

class DocumentRepository:
    def __init__(self, db):
        self.db = db

    async def get_all_document_list(self, user_id: str):
        try:
            LeaderUser = aliased(UserTeam)
            stmt = (
                select(
                    Document.title,
                    Document.file_path,
                    func.coalesce(RecentDocument.accessed_at, Document.register_date).label("access_at"),
                    DocumentRelation.team_id,
                    LeaderUser.user_id.label("leader_name")
                )
                .join(DocumentRelation, DocumentRelation.document_id == Document.id)
                .outerjoin(
                    RecentDocument,
                    (cast(RecentDocument.document_id, Integer) == Document.id) & (RecentDocument.user_id == user_id),
                )
                .join(LeaderUser, (LeaderUser.team_id == DocumentRelation.team_id) & (LeaderUser.leader == True))
                .where(
                    and_(
                        DocumentRelation.creator_id == user_id,
                        Document.is_delete == False,
                    )
                )
            )

            result = await self.db.execute(stmt)
            rows = result.mappings().all()  # dict 형태처럼 접근 가능하게 변환

            # 2. 리스트 컴프리헨션을 사용하여 스키마로 변환
            return [
                DocumentDataSchema(
                    title=row["title"],
                    file_path=row["file_path"],
                    team_id=row["team_id"],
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

            stmt_select = select(Document.file_path).where(Document.id.in_(int_ids))
            result = await self.db.execute(stmt_select)
            file_paths = result.scalars().all()

            str_ids = [str(doc_id) for doc_id in int_ids]

            stmt_trash = delete(AllTrashDocument).where(
                (AllTrashDocument.document_id.in_(str_ids)) & (AllTrashDocument.user_id == user_id)
            )
            stmt_document = delete(Document).where(Document.id.in_(int_ids))
            stmt_relation = delete(DocumentRelation).where(
                (DocumentRelation.document_id.in_(int_ids)) & (DocumentRelation.creator_id == user_id)
            )
            stmt_recent = delete(RecentDocument).where(
                (RecentDocument.document_id.in_(str_ids)) & (RecentDocument.user_id == user_id)
            )

            await self.db.execute(stmt_document)
            await self.db.execute(stmt_relation)
            await self.db.execute(stmt_trash)
            await self.db.execute(stmt_recent)

            await self.db.commit()

            for f_path in file_paths:
                if f_path:
                    file_to_delete = Path(f_path)
                    if file_to_delete.exists():
                        file_to_delete.unlink()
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
                document_id = str(document_id)
            )
            self.db.add(trash)

            await self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    async def get_trash_file_path(self, user_id: str) -> list[DocumentDataSchema]:
        try:
            LeaderUser = aliased(UserTeam)

            stmt = (
                select(
                    Document.title,
                    Document.file_path,
                    DocumentRelation.team_id,
                    LeaderUser.user_id.label("team_leader"),
                    func.coalesce(RecentDocument.accessed_at, Document.register_date).label("access_at")
                )
                .join(
                    AllTrashDocument,
                    cast(AllTrashDocument.document_id, Integer) == Document.id
                )
                .join(
                    DocumentRelation,
                    DocumentRelation.document_id == Document.id
                )
                .outerjoin(
                    RecentDocument,
                    (cast(RecentDocument.document_id, Integer) == Document.id) & (RecentDocument.user_id == user_id)
                )
                .join(
                    LeaderUser,
                    (LeaderUser.team_id == DocumentRelation.team_id) & (LeaderUser.leader == True)
                )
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
                    title=row["title"],
                    file_path=row["file_path"],
                    team_id=row["team_id"],
                    team_leader=row["team_leader"],
                    access_at=row["access_at"]
                )
                for row in rows
            ]

        except Exception as e:
            print(f"Error fetching trash list: {e}")
            raise

    async def get_recent_list_by_user_id(self, user_id: str) -> list[DocumentDataSchema]:
        """
        최신 문서함 목록 조회 (팀 정보 및 리더 정보 포함).
        RecentDocument의 document_id(VARCHAR)를 Document.id(Integer)와 cast 조인합니다.
        """
        try:
            # 리더 정보를 조회하기 위한 별칭 설정
            LeaderUser = aliased(UserTeam)

            stmt = (
                select(
                    Document.title,
                    Document.file_path,
                    DocumentRelation.team_id,
                    LeaderUser.user_id.label("team_leader"),
                    func.coalesce(RecentDocument.accessed_at, Document.register_date).label("access_at")
                )
                .join(
                    Document,
                    Document.id == cast(RecentDocument.document_id, Integer)
                )
                .join(
                    DocumentRelation,
                    DocumentRelation.document_id == Document.id
                )
                .join(
                    LeaderUser,
                    (LeaderUser.team_id == DocumentRelation.team_id) & (LeaderUser.leader == True)
                )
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

            # DocumentDataSchema 양식에 맞춰 리스트 반환
            return [
                DocumentDataSchema(
                    title=row["title"],
                    file_path=row["file_path"],
                    team_id=row["team_id"],
                    team_leader=row["team_leader"],
                    access_at=row["access_at"]
                )
                for row in rows
            ]

        except Exception as e:
            # 에러 로깅 추가 권장
            print(f"Error in get_recent_list: {e}")
            raise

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
            print(f"조회 중 오류 발생: {e}")
            raise

    get_file_path_and_team_id = get_file_path_and_team_info  # 별칭

    async def set_document_workflow_status(self, document_id: int, status: str) -> None:
        """문서 workflow status 업데이트 (editing, pending, approved 등)."""
        stmt = update(Document).where(Document.id == document_id).values(status=status)
        await self.db.execute(stmt)
        await self.db.commit()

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