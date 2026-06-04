"""챗봇이 사용하는 공통 DB 조회 repo.

AI 서비스에는 ORM 모델 정의가 없으므로(백엔드가 소유) raw SQL 로 조회한다.
평가 도구가 팀장(approver)의 승인 문서 프로필을 모아 기준 프로필을 만들 때 사용.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def _session_factory():
    """depends.py 와 동일한 ENV 기준으로 SessionLocal 을 선택한다."""
    if os.getenv("ENV", "local") == "production":
        from infra.db.mariadb_session import SessionLocal
    else:
        from infra.db.local_develop_session import SessionLocal
    return SessionLocal


# 승인된(active) 문서들의 프로필을 approver 기준으로 조회
_APPROVED_PROFILES_SQL = text(
    """
    SELECT dp.profile_data
    FROM document_profile dp
    JOIN document_relation dr ON dr.document_id = dp.document_id
    JOIN document d           ON d.id = dp.document_id
    WHERE dr.approver_id = :approver_id
      AND d.status = 'approved'
      AND d.is_archived = 0
    """
)


def get_approved_profiles_by_approver(
    approver_id: str,
    session: Optional[Session] = None,
) -> list[dict[str, Any]]:
    """approver_id 의 승인 문서 프로필(profile_data) 리스트를 반환한다.

    Args:
        approver_id: 팀장(승인자) user_id.
        session: 테스트용 주입 세션. 없으면 자체 세션을 열고 닫는다.

    Returns:
        profile_data dict 리스트. 결과 없으면 빈 리스트.
    """
    if not approver_id:
        return []

    own_session = session is None
    db = session or _session_factory()()
    try:
        rows = db.execute(_APPROVED_PROFILES_SQL, {"approver_id": approver_id}).fetchall()
    except Exception as exc:
        logger.warning("승인 문서 프로필 조회 실패(approver_id=%s): %s", approver_id, exc, exc_info=True)
        return []
    finally:
        if own_session:
            db.close()

    profiles: list[dict[str, Any]] = []
    for row in rows:
        parsed = _coerce_profile(row[0])
        if parsed is not None:
            profiles.append(parsed)
    return profiles


def _coerce_profile(raw: Any) -> Optional[dict[str, Any]]:
    """JSON 컬럼 값을 dict 로 정규화 (드라이버에 따라 str 또는 dict)."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, (str, bytes, bytearray)):
        try:
            value = json.loads(raw)
        except (ValueError, TypeError):
            return None
        return value if isinstance(value, dict) else None
    return None
