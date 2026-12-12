"""
PrometheusMiddleware JWT 검증/해시 라벨링 테스트.

- 유효한 access_token → user_requests_total 증가 (sha256 hash 라벨)
- 서명 위조된 unsigned JWT → 증가하지 않음 (공격 거절)
- 토큰 없음 → 증가하지 않음 (익명)
"""
import hashlib

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.config import settings
from middleware.prometheus_middleware import PrometheusMiddleware, user_request_count


def _make_app():
    app = FastAPI()
    app.add_middleware(PrometheusMiddleware)

    @app.get("/ping")
    def ping():
        return {"ok": True}

    return app


def _get_label_value(user_id_hash: str, endpoint: str = "/ping") -> float:
    return user_request_count.labels(user_id=user_id_hash, endpoint=endpoint)._value.get()


def test_valid_jwt_increments_hashed_label():
    app = _make_app()
    client = TestClient(app)

    token = jwt.encode(
        {"sub": "alice", "type": "access"},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    expected_hash = hashlib.sha256("alice".encode("utf-8")).hexdigest()[:16]
    before = _get_label_value(expected_hash)

    client.get("/ping", cookies={"access_token": token})

    after = _get_label_value(expected_hash)
    assert after == before + 1, "유효한 JWT로 요청 시 해시 라벨 카운터가 증가해야 함"


def test_unsigned_jwt_is_rejected():
    """서명 없는 JWT (alg=none)는 거절되어야 함 — 공격자 스푸핑 방지"""
    app = _make_app()
    client = TestClient(app)

    # alg=none 토큰: header.payload. (서명 없음)
    forged_token = jwt.encode({"sub": "victim"}, key="", algorithm="none")
    forged_hash = hashlib.sha256("victim".encode("utf-8")).hexdigest()[:16]
    before = _get_label_value(forged_hash)

    client.get("/ping", cookies={"access_token": forged_token})

    after = _get_label_value(forged_hash)
    assert after == before, "서명 없는 JWT는 카운터를 증가시키면 안 됨"


def test_wrongly_signed_jwt_is_rejected():
    """다른 키로 서명된 JWT도 거절"""
    app = _make_app()
    client = TestClient(app)

    forged_token = jwt.encode(
        {"sub": "victim2"},
        key="wrong-secret-key",
        algorithm=settings.ALGORITHM,
    )
    forged_hash = hashlib.sha256("victim2".encode("utf-8")).hexdigest()[:16]
    before = _get_label_value(forged_hash)

    client.get("/ping", cookies={"access_token": forged_token})

    after = _get_label_value(forged_hash)
    assert after == before


def test_no_cookie_does_not_crash():
    """쿠키 없이도 요청이 정상 처리되어야 함 (익명 트래킹)"""
    app = _make_app()
    client = TestClient(app)
    response = client.get("/ping")
    assert response.status_code == 200


def test_malformed_token_does_not_crash():
    """깨진 토큰을 보내도 500이 아닌 200으로 처리 (graceful)"""
    app = _make_app()
    client = TestClient(app)
    response = client.get("/ping", cookies={"access_token": "not.a.jwt"})
    assert response.status_code == 200


def test_label_does_not_expose_raw_user_id():
    """메트릭 label은 원본 user_id가 아닌 hash여야 함 (enumerate 방지)"""
    app = _make_app()
    client = TestClient(app)

    token = jwt.encode(
        {"sub": "secret_user_xyz"},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    client.get("/ping", cookies={"access_token": token})

    # 원본 ID로 조회한 카운터는 존재하지 않아야 함 (또는 0)
    raw_value = _get_label_value("secret_user_xyz")
    assert raw_value == 0, "원본 user_id가 label로 노출되면 안 됨"

    # hash된 값으로는 조회 가능
    hashed = hashlib.sha256("secret_user_xyz".encode()).hexdigest()[:16]
    assert _get_label_value(hashed) > 0
