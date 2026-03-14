from __future__ import annotations

import json
from typing import Tuple

import pytest
from fastapi import HTTPException
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.routers import practice_history as ph_router
from app.models.user import User
from app.models.session import Session as UserSession
from app.models.practice_history import PracticeHistory
from app.models.module import Module


# =====================================================================
# Shared fixture: provide a clean DB Session for tests in this file
# =====================================================================

@pytest.fixture
def db():
    """
    Each test uses a new Session and we clear the tables related to practice_history.
    Deletion order: child tables -> parent tables to avoid foreign key issues.
    """
    session = SessionLocal()

    for table in [
        "attempts",          # Put child tables as early as possible
        "practice_history",
        "sessions",
        "modules",
        "users",
    ]:
        try:
            session.execute(text(f"DELETE FROM {table}"))
        except Exception:
            # Some tables may not exist in certain SQLite snapshots; ignore those cases.
            pass

    session.commit()

    try:
        yield session
    finally:
        session.close()


# =====================================================================
# Helpers: create User + Session + Module
# =====================================================================

def _create_user_with_session(db: Session) -> Tuple[User, str]:
    """
    User.id is not autoincrement in this setup, so we generate it as max(id) + 1.
    """
    max_id = db.query(func.max(User.id)).scalar()
    next_id = (max_id or 0) + 1

    user = User(
        id=next_id,
        email=f"user{next_id}@example.com",
        username=f"user{next_id}",
        password_hash="dummy-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = f"token-{user.id}"
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()

    return user, token


def _create_module(db: Session, name: str = "Test Module") -> Module:
    module = Module(
        curriculum_code="AC",
        year_level=6,
        module_name=name,
    )
    db.add(module)
    db.commit()
    db.refresh(module)
    return module


# =====================================================================
# I. Unit tests: _jwt logic
# =====================================================================

def test_jwt_prefers_token_param():
    """
    When both token param and Authorization are provided,
    the token param should take precedence.
    """
    jwt = ph_router._jwt(
        authorization="Bearer should-be-ignored",
        token="explicit-token",
    )
    assert jwt == "explicit-token"


def test_jwt_extracts_from_authorization():
    """
    When only Authorization: Bearer xxx is provided,
    token should be extracted from the header.
    """
    jwt = ph_router._jwt(
        authorization="Bearer abc.def.ghi",
        token=None,
    )
    assert jwt == "abc.def.ghi"


def test_jwt_raises_when_missing_both():
    """
    When both Authorization and token are missing,
    raise 401 with 'token required'.
    """
    with pytest.raises(HTTPException) as exc_info:
        ph_router._jwt(
            authorization=None,
            token=None,
        )
    err = exc_info.value
    assert err.status_code == 401
    assert err.detail == "token required"


def test_jwt_raises_when_header_malformed():
    """
    When Authorization is not in Bearer format (e.g. Basic),
    it is treated as missing token → 401 'token required'.
    """
    with pytest.raises(HTTPException) as exc_info:
        ph_router._jwt(
            authorization="Basic xxx",
            token=None,
        )
    err = exc_info.value
    assert err.status_code == 401
    assert err.detail == "token required"


# =====================================================================
# II. Integration tests: POST /practice_history (create practice record)
# =====================================================================

def test_create_practice_history_requires_token(client):
    """
    Calling without token/Authorization → 401 'token required'.
    """
    resp = client.post("/practice_history", json={})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_create_practice_history_unauthorized_when_session_missing(client):
    """
    Token is provided, but no matching row in sessions table → 401 'unauthorized'.
    """
    payload = {
        "module_id": 1,
        "worksheet_id": "w1",
        "correct_count": 1,
        "total_count": 1,
        "score_percentage": 100,
        "items": [],
    }
    resp = client.post("/practice_history?token=non-existent", json=payload)
    assert resp.status_code == 401
    assert resp.json()["detail"] == "unauthorized"


def test_create_practice_history_success(client, db):
    """
    Happy path:
    - Valid user + session exist;
    - POST /practice_history creates a record;
    - practice_history table persists the correct data.
    """
    user, token = _create_user_with_session(db)
    module = _create_module(db, name="Number & Algebra")

    payload = {
        "module_id": module.id,
        "worksheet_id": "u_m_hash",
        "curriculum": "AC",
        "year": 6,
        "correct_count": 10,
        "total_count": 12,
        "score_percentage": 83,
        "time_ms": 120000,
        "items": [
            {"question_id": 1, "user_answer": "A", "is_correct": True},
            {"question_id": 2, "user_answer": "B", "is_correct": False},
        ],
    }

    resp = client.post("/practice_history", params={"token": token}, json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    rec_id = data["id"]

    rec = db.query(PracticeHistory).filter(PracticeHistory.id == rec_id).first()
    assert rec is not None
    assert rec.user_id == user.id
    assert rec.module_id == module.id
    assert rec.worksheet_id == "u_m_hash"
    assert rec.curriculum == "AC"
    assert rec.year == 6
    assert rec.correct_count == 10
    assert rec.total_count == 12
    assert rec.score_percentage == 83
    assert rec.time_ms == 120000
    assert rec.created_at is not None

    stored_items = json.loads(rec.result_json)
    assert stored_items == payload["items"]


# =====================================================================
# III. Integration tests: GET /practice_history (list)
# =====================================================================

def test_list_practice_history_requires_auth(client):
    resp = client.get("/practice_history")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_list_practice_history_only_returns_current_user(client, db):
    """
    Create two users:
    - user1 has one practice record;
    - user2 has one practice record as well;
    When calling /practice_history with user1's token, only user1's record
    should be returned.
    """
    user1, token1 = _create_user_with_session(db)
    user2, token2 = _create_user_with_session(db)
    m1 = _create_module(db, name="Module U1")
    m2 = _create_module(db, name="Module U2")

    # Record for user1
    client.post(
        "/practice_history",
        params={"token": token1},
        json={
            "module_id": m1.id,
            "worksheet_id": "w_u1",
            "curriculum": "AC",
            "year": 5,
            "correct_count": 5,
            "total_count": 6,
            "score_percentage": 83,
            "items": [],
        },
    )

    # Record for user2
    client.post(
        "/practice_history",
        params={"token": token2},
        json={
            "module_id": m2.id,
            "worksheet_id": "w_u2",
            "curriculum": "AC",
            "year": 6,
            "correct_count": 6,
            "total_count": 6,
            "score_percentage": 100,
            "items": [],
        },
    )

    resp = client.get("/practice_history", params={"token": token1})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    items = data["items"]

    assert len(items) == 1
    item = items[0]
    assert item["worksheet_id"] == "w_u1"
    assert item["module_name"] == "Module U1"
    assert item["correct_count"] == 5
    assert item["total_count"] == 6


# =====================================================================
# IV. Integration tests: GET /practice_history/{id} (detail)
# =====================================================================

def test_get_practice_history_requires_auth(client):
    resp = client.get("/practice_history/1")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_get_practice_history_not_found(client, db):
    user, token = _create_user_with_session(db)

    resp = client.get("/practice_history/99999", params={"token": token})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "not found"


def test_get_practice_history_success(client, db):
    """
    Happy path:
    - First POST to create a record;
    - Then GET /practice_history/{id};
    - All fields and the items detail should match.
    """
    user, token = _create_user_with_session(db)
    module = _create_module(db, name="Module Detail")

    items = [
        {"question_id": 10, "user_answer": "C", "is_correct": True},
        {"question_id": 11, "user_answer": "D", "is_correct": False},
    ]

    resp_create = client.post(
        "/practice_history",
        params={"token": token},
        json={
            "module_id": module.id,
            "worksheet_id": "history-detail",
            "curriculum": "AC",
            "year": 6,
            "correct_count": 1,
            "total_count": 2,
            "score_percentage": 50,
            "time_ms": 30000,
            "items": items,
        },
    )
    assert resp_create.status_code == 200
    rec_id = resp_create.json()["id"]

    resp = client.get(f"/practice_history/{rec_id}", params={"token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    item = data["item"]

    assert item["id"] == rec_id
    assert item["module_id"] == module.id
    assert item["module_name"] == "Module Detail"
    assert item["worksheet_id"] == "history-detail"
    assert item["curriculum"] == "AC"
    assert item["year"] == 6
    assert item["correct_count"] == 1
    assert item["total_count"] == 2
    assert item["score_percentage"] == 50
    assert item["time_ms"] == 30000
    assert item["items"] == items


def test_get_practice_history_for_other_user_404(client, db):
    """
    The record belongs to user2; accessing it with user1's token
    should return 404 'not found'.
    """
    user1, token1 = _create_user_with_session(db)
    user2, token2 = _create_user_with_session(db)
    module = _create_module(db, name="Module X")

    resp_create = client.post(
        "/practice_history",
        params={"token": token2},
        json={
            "module_id": module.id,
            "worksheet_id": "user2-only",
            "correct_count": 1,
            "total_count": 1,
            "score_percentage": 100,
            "items": [],
        },
    )
    rec_id = resp_create.json()["id"]

    resp = client.get(f"/practice_history/{rec_id}", params={"token": token1})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "not found"


# =====================================================================
# V. Integration tests: DELETE /practice_history/{id}
# =====================================================================

def test_delete_practice_history_requires_auth(client):
    resp = client.delete("/practice_history/1")
    assert resp.status_code == 401
    # Raised as 'token required' (from _jwt)
    assert resp.json()["detail"] == "token required"


def test_delete_practice_history_for_other_user_forbidden(client, db):
    """
    The record belongs to user2; deleting it with user1's token:
    - SQL WHERE clause includes user_id;
    - Record is not found → 404.
    """
    user1, token1 = _create_user_with_session(db)
    user2, token2 = _create_user_with_session(db)
    module = _create_module(db, name="Module Y")

    resp_create = client.post(
        "/practice_history",
        params={"token": token2},
        json={
            "module_id": module.id,
            "worksheet_id": "user2-delete",
            "correct_count": 2,
            "total_count": 3,
            "score_percentage": 66,
            "items": [],
        },
    )
    rec_id = resp_create.json()["id"]

    resp = client.delete(f"/practice_history/{rec_id}", params={"token": token1})
    assert resp.status_code == 404
    assert "Practice history not found" in resp.json()["detail"]


def test_delete_practice_history_success(client, db):
    """
    Normal delete:
    - The user has a record;
    - DELETE /practice_history/{id} → ok=True;
    - The row in practice_history is removed.
    (Cleanup logic for related rows in attempts also runs,
     but we do not force inserting attempts in this test.)
    """
    user, token = _create_user_with_session(db)
    module = _create_module(db, name="Module Z")

    resp_create = client.post(
        "/practice_history",
        params={"token": token},
        json={
            "module_id": module.id,
            "worksheet_id": "to-delete",
            "correct_count": 3,
            "total_count": 4,
            "score_percentage": 75,
            "time_ms": 20000,
            "items": [
                {"question_id": 100, "user_answer": "A", "is_correct": True},
                {"question_id": 101, "user_answer": "B", "is_correct": False},
            ],
        },
    )
    rec_id = resp_create.json()["id"]

    # Confirm the record exists
    assert db.query(PracticeHistory).filter(PracticeHistory.id == rec_id).first() is not None

    resp = client.delete(f"/practice_history/{rec_id}", params={"token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    # Query again: record should be gone
    assert db.query(PracticeHistory).filter(PracticeHistory.id == rec_id).first() is None