"""
DocumentRepository 권한/프로파일/승인 문서 관련 메서드 유닛 테스트.
인메모리 SQLite를 사용하여 실제 SQL이 올바르게 동작하는지 검증한다.
"""
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from models import Base, Document, DocumentRelation, DocumentProfile, UserTeam
from service.document.repo.document_repo import DocumentRepository

SQLALCHEMY_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
async def db_session():
    engine = create_async_engine(SQLALCHEMY_DATABASE_URL)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_session() as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
def repo(db_session):
    return DocumentRepository(db=db_session)


@pytest.fixture
async def seed(db_session):
    """테스트 데이터:
    - team TEAM_A: creator=alice, approver=boss, members={alice, bob, boss}
    - team TEAM_B: creator=charlie, members={charlie}
    - document 1: TEAM_A, creator=alice, approver=boss, status=approved
    - document 2: TEAM_A, creator=alice, approver=boss, status=completed
    - document 3: TEAM_B, creator=charlie, approver=None, status=approved
    """
    members = [
        UserTeam(team_id="TEAM_A", user_id="alice", leader=False),
        UserTeam(team_id="TEAM_A", user_id="bob", leader=False),
        UserTeam(team_id="TEAM_A", user_id="boss", leader=True),
        UserTeam(team_id="TEAM_B", user_id="charlie", leader=True),
    ]
    for m in members:
        db_session.add(m)

    docs = [
        Document(id=1, title="doc1.pdf", file_path="/t/a/1.pdf", extension="pdf", status="approved"),
        Document(id=2, title="doc2.pdf", file_path="/t/a/2.pdf", extension="pdf", status="completed"),
        Document(id=3, title="doc3.pdf", file_path="/t/b/3.pdf", extension="pdf", status="approved"),
    ]
    for d in docs:
        db_session.add(d)

    relations = [
        DocumentRelation(document_id=1, team_id="TEAM_A", creator_id="alice", approver_id="boss"),
        DocumentRelation(document_id=2, team_id="TEAM_A", creator_id="alice", approver_id="boss"),
        DocumentRelation(document_id=3, team_id="TEAM_B", creator_id="charlie", approver_id=None),
    ]
    for r in relations:
        db_session.add(r)

    await db_session.commit()
    return {"team_a_member_ids": ["alice", "bob", "boss"], "stranger": "mallory"}


# ─────────────────────────────────────────────────────────
# check_document_access
# ─────────────────────────────────────────────────────────

async def test_access_by_creator(repo, seed):
    assert await repo.check_document_access("alice", 1) is True


async def test_access_by_approver(repo, seed):
    assert await repo.check_document_access("boss", 1) is True


async def test_access_by_team_member_not_creator(repo, seed):
    """같은 팀의 다른 멤버도 읽기 접근 허용"""
    assert await repo.check_document_access("bob", 1) is True


async def test_access_denied_for_other_team(repo, seed):
    """TEAM_B의 charlie는 TEAM_A 문서에 접근 불가"""
    assert await repo.check_document_access("charlie", 1) is False


async def test_access_denied_for_stranger(repo, seed):
    """어떤 팀에도 속하지 않은 사용자는 거절"""
    assert await repo.check_document_access("mallory", 1) is False


async def test_access_denied_for_nonexistent_document(repo, seed):
    assert await repo.check_document_access("alice", 9999) is False


# ─────────────────────────────────────────────────────────
# check_document_writer (creator only)
# ─────────────────────────────────────────────────────────

async def test_writer_creator_allowed(repo, seed):
    assert await repo.check_document_writer("alice", 1) is True


async def test_writer_team_member_denied(repo, seed):
    """팀 멤버여도 creator가 아니면 쓰기 거절 (integrity 보호)"""
    assert await repo.check_document_writer("bob", 1) is False


async def test_writer_approver_denied(repo, seed):
    """approver도 creator가 아니면 쓰기 거절"""
    assert await repo.check_document_writer("boss", 1) is False


async def test_writer_stranger_denied(repo, seed):
    assert await repo.check_document_writer("mallory", 1) is False


# ─────────────────────────────────────────────────────────
# check_team_membership
# ─────────────────────────────────────────────────────────

async def test_team_membership_positive(repo, seed):
    assert await repo.check_team_membership("alice", "TEAM_A") is True
    assert await repo.check_team_membership("bob", "TEAM_A") is True
    assert await repo.check_team_membership("charlie", "TEAM_B") is True


async def test_team_membership_negative(repo, seed):
    assert await repo.check_team_membership("charlie", "TEAM_A") is False
    assert await repo.check_team_membership("mallory", "TEAM_A") is False


# ─────────────────────────────────────────────────────────
# 승인 문서 조회
# ─────────────────────────────────────────────────────────

async def test_get_team_id_by_document(repo, seed):
    assert await repo.get_team_id_by_document(1) == "TEAM_A"
    assert await repo.get_team_id_by_document(3) == "TEAM_B"
    assert await repo.get_team_id_by_document(9999) is None


async def test_get_approved_documents_by_team(repo, seed):
    rows = await repo.get_approved_documents_by_team("TEAM_A")
    # doc 1만 status=approved, doc 2는 completed
    assert len(rows) == 1
    assert rows[0]["id"] == 1
    assert rows[0]["title"] == "doc1.pdf"
    assert rows[0]["approver_id"] == "boss"


async def test_get_approved_documents_empty_team(repo, seed):
    rows = await repo.get_approved_documents_by_team("NOEXIST")
    assert rows == []


async def test_get_latest_approved_document(repo, seed):
    row = await repo.get_latest_approved_document("TEAM_A")
    assert row is not None
    assert row["id"] == 1


async def test_get_latest_approved_document_none(repo, seed):
    row = await repo.get_latest_approved_document("NOEXIST")
    assert row is None


# ─────────────────────────────────────────────────────────
# DocumentProfile CRUD (upsert)
# ─────────────────────────────────────────────────────────

async def test_save_and_get_document_profile(repo, seed):
    profile = {"version": "v1.0.0", "structure": {"line_count": 10}}
    await repo.save_document_profile(document_id=1, profile_data=profile, version="v1.0.0")

    saved = await repo.get_document_profile(1)
    assert saved == profile


async def test_save_document_profile_upsert(repo, seed):
    """같은 document_id에 두 번 저장 시 update 동작"""
    await repo.save_document_profile(1, {"version": "v1", "n": 1}, "v1")
    await repo.save_document_profile(1, {"version": "v2", "n": 2}, "v2")

    saved = await repo.get_document_profile(1)
    assert saved["n"] == 2
    assert saved["version"] == "v2"


async def test_get_document_profile_not_exists(repo, seed):
    assert await repo.get_document_profile(9999) is None
