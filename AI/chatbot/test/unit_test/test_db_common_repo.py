"""db_common_repo.get_approved_profiles_by_approver 테스트.

in-memory SQLite 에 백엔드 3개 테이블(document/document_relation/document_profile)
최소 스키마를 만들고 JOIN/필터 쿼리를 검증한다.
"""
import json

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from chatbot.langchain_service.repos.db_common_repo import (
    get_approved_profiles_by_approver,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE document (id INTEGER PRIMARY KEY, status TEXT, is_archived INTEGER)"
        ))
        conn.execute(text(
            "CREATE TABLE document_relation (document_id INTEGER, approver_id TEXT)"
        ))
        conn.execute(text(
            "CREATE TABLE document_profile (document_id INTEGER, profile_data TEXT)"
        ))
    Session = sessionmaker(bind=engine)
    db = Session()
    yield db
    db.close()


def _seed(db, doc_id, approver, status, archived, profile):
    db.execute(text("INSERT INTO document VALUES (:i, :s, :a)"),
               {"i": doc_id, "s": status, "a": archived})
    db.execute(text("INSERT INTO document_relation VALUES (:i, :ap)"),
               {"i": doc_id, "ap": approver})
    db.execute(text("INSERT INTO document_profile VALUES (:i, :p)"),
               {"i": doc_id, "p": json.dumps(profile)})
    db.commit()


class TestGetApprovedProfiles:
    def test_empty_approver_id(self, session):
        assert get_approved_profiles_by_approver("", session=session) == []

    def test_returns_approved_only(self, session):
        _seed(session, 1, "leaderA", "approved", 0, {"version": "v1.0.0", "structure": {"line_count": 5}})
        _seed(session, 2, "leaderA", "completed", 0, {"version": "v1.0.0"})  # not approved
        _seed(session, 3, "leaderA", "approved", 1, {"version": "v1.0.0"})   # archived
        _seed(session, 4, "leaderB", "approved", 0, {"version": "v1.0.0"})   # other approver

        out = get_approved_profiles_by_approver("leaderA", session=session)
        assert len(out) == 1
        assert out[0]["structure"]["line_count"] == 5

    def test_multiple_profiles(self, session):
        _seed(session, 1, "L", "approved", 0, {"version": "v1.0.0", "structure": {"line_count": 1}})
        _seed(session, 2, "L", "approved", 0, {"version": "v1.0.0", "structure": {"line_count": 2}})
        out = get_approved_profiles_by_approver("L", session=session)
        assert len(out) == 2

    def test_no_match_returns_empty(self, session):
        assert get_approved_profiles_by_approver("ghost", session=session) == []
