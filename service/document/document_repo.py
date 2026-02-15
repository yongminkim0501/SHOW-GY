import uuid
from sqlalchemy import select, delete, and_, update, desc
from bs4 import BeautifulSoup

from models import Document, DocumentRelation, RecentDocument

class DocumentRepository:
    def __init__(self, db):
        self.db = db

    async def get_recent_list_by_user_id(self, user_id: str):
        try:
            stmt = (
                select(
                    RecentDocument.doucment_id,
                    RecentDocument.accessed_at,
                    Document.title,
                    Document.extension,
                    Document.file_path,
                    Document.status
                )
                .join(Document, RecentDocument.document_id == Document.id)
                .where(RecentDocument.user_id == user_id)
                .order_by(desc(RecentDocument.accessed_at))
                .limit(10)
            )
            result = await self.db.execute(stmt)

            recent_documents = []
            for row in result.all():
                recent_documents.append({
                    "document_id": row.document_id,
                    "title": row.title,
                    "extension": row.extension,
                    "file_path": row.file_path,
                    "status": row.status,
                    "accessed_at": row.accessed_at
                })
            return recent_documents
        except Exception:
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
            return result.scalars().first() is True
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