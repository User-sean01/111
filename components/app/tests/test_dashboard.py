from __future__ import annotations
from datetime import datetime, date

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from app.core.db import SessionLocal
from app.routers import dashboard as dashboard_router
from app.models.user import User
from app.models.session import Session as UserSession
from app.models.module import Module
from app.models.concept import Concept


# =====================================================================
# Shared fixture: provide a clean DB Session for this test module
# =====================================================================

@pytest.fixture
def db():
    """
    Each test uses a fresh Session and clears the tables related to the
    dashboard feature.

    Tables are deleted in child → parent order to avoid foreign key issues.
    """
    session = SessionLocal()

    # Clear tables in FK dependency order (child to parent).
    # If a table does not exist (or is empty), swallow the error.
    for table in [
        "user_concept_mastery",
        "attempts",
        "questions",
        "concepts",
        "modules",
        "sessions",
        "users",
    ]:
        try:
            session.execute(text(f"DELETE FROM {table}"))
        except Exception:
            pass

    session.commit()

    try:
        yield session
    finally:
        session.close()


# =====================================================================
# Helpers: create User / Session / Module / Concept
# =====================================================================

def _create_user(db: Session, grade_level: int | None = None) -> User:
    """
    Create a User with an explicit id (User.id is not autoincrement),
    using max(id) + 1.
    """
    max_id = db.query(func.max(User.id)).scalar()
    next_id = (max_id or 0) + 1

    user = User(
        id=next_id,
        email=f"user{next_id}@example.com",
        username=f"user{next_id}",
        password_hash="dummy-hash",
        age=12,
        grade_level=grade_level,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _create_user_with_session(db: Session, grade_level: int | None = None) -> tuple[User, str]:
    """
    Create a User plus a Session row, and return (user, token) for
    authenticated API tests.
    """
    user = _create_user(db, grade_level=grade_level)
    token = f"test-token-{user.id}"
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()
    return user, token


def _create_module_and_concepts(
    db: Session,
    curriculum: str = "NSW",
    year: int = 5,
    n_concepts: int = 2,
) -> tuple[Module, list[Concept]]:
    """
    Create a Module and a number of Concept rows.

    No questions/attempts are created, so mastery should be 0
    (denom.total_w = 0) for all of them.
    """
    module = Module(
        curriculum_code=curriculum,
        year_level=year,
        module_name="Number and Algebra",
    )
    db.add(module)
    db.commit()
    db.refresh(module)

    concepts: list[Concept] = []
    for i in range(n_concepts):
        c = Concept(
            concept_code=f"C{i+1}",
            module_id=module.id,
            topic=f"Topic {i+1}",
            learning_objective=f"Learning objective {i+1}",
        )
        db.add(c)
        concepts.append(c)
    db.commit()

    return module, concepts


# =====================================================================
# I. Unit tests: _jwt helper (pure parameter logic)
# =====================================================================

def test_jwt_prefers_token_param():
    """
    When both token and Authorization are provided, the token query param
    should take precedence.
    """
    jwt = dashboard_router._jwt(
        authorization="Bearer should-be-ignored",
        token="explicit-token",
    )
    assert jwt == "explicit-token"


def test_jwt_extracts_from_authorization():
    """
    When only Authorization: Bearer xxx is provided, extract the token
    from the header.
    """
    jwt = dashboard_router._jwt(
        authorization="Bearer abc.def.ghi",
        token=None,
    )
    assert jwt == "abc.def.ghi"


def test_jwt_raises_when_missing_both():
    """
    If both Authorization and token are missing, raise 401 'token required'.
    """
    with pytest.raises(HTTPException) as exc_info:
        dashboard_router._jwt(
            authorization=None,
            token=None,
        )
    err = exc_info.value
    assert err.status_code == 401
    assert err.detail == "token required"


def test_jwt_raises_when_header_malformed():
    """
    If Authorization is not in Bearer format (e.g. Basic), treat it as
    missing and raise 401 'token required'.
    """
    with pytest.raises(HTTPException) as exc_info:
        dashboard_router._jwt(
            authorization="Basic xxxxxx",
            token=None,
        )
    err = exc_info.value
    assert err.status_code == 401
    assert err.detail == "token required"


# =====================================================================
# II. DB-backed “unit tests” for _ensure_user_mastery_seed
# =====================================================================

def test_ensure_user_mastery_seed_inserts_mastery_when_none_exist(db):
    """
    If a user has grade_level and there are concepts for that year,
    and user_concept_mastery is initially empty, then a single call to
    _ensure_user_mastery_seed should insert assessing/mastery=0 rows for
    all those concepts for this user.
    """
    user = _create_user(db, grade_level=5)
    module, concepts = _create_module_and_concepts(db, year=5, n_concepts=3)

    cnt_before = db.execute(
        text("SELECT COUNT(1) FROM user_concept_mastery WHERE user_id=:uid"),
        {"uid": user.id},
    ).scalar()
    assert cnt_before == 0

    dashboard_router._ensure_user_mastery_seed(db, user.id)

    rows = db.execute(
        text(
            "SELECT concept_id, mastery, status "
            "FROM user_concept_mastery "
            "WHERE user_id=:uid ORDER BY concept_id"
        ),
        {"uid": user.id},
    ).mappings().all()

    assert len(rows) == len(concepts)
    # Each record should have mastery = 0 and status = 'assessing'
    for r in rows:
        assert float(r["mastery"]) == 0.0
        assert r["status"] == "assessing"


def test_ensure_user_mastery_seed_is_idempotent(db):
    """
    If _ensure_user_mastery_seed has already been run, calling it again
    must not insert duplicate rows.
    """
    user = _create_user(db, grade_level=5)
    _create_module_and_concepts(db, year=5, n_concepts=2)

    dashboard_router._ensure_user_mastery_seed(db, user.id)
    cnt1 = db.execute(
        text("SELECT COUNT(1) FROM user_concept_mastery WHERE user_id=:uid"),
        {"uid": user.id},
    ).scalar()

    dashboard_router._ensure_user_mastery_seed(db, user.id)
    cnt2 = db.execute(
        text("SELECT COUNT(1) FROM user_concept_mastery WHERE user_id=:uid"),
        {"uid": user.id},
    ).scalar()

    assert cnt1 == cnt2


def test_ensure_user_mastery_seed_skips_when_no_grade(db):
    """
    If user.grade_level is None, _ensure_user_mastery_seed should do
    nothing (no mastery rows inserted).
    """
    user = _create_user(db, grade_level=None)
    _create_module_and_concepts(db, year=5, n_concepts=2)

    dashboard_router._ensure_user_mastery_seed(db, user.id)

    cnt = db.execute(
        text("SELECT COUNT(1) FROM user_concept_mastery WHERE user_id=:uid"),
        {"uid": user.id},
    ).scalar()
    assert cnt == 0


# =====================================================================
# III. Integration tests: GET /dashboard/curricula
# =====================================================================

def test_list_curricula_requires_token(client):
    """
    GET /dashboard/curricula without token/Authorization → 401 'token required'.
    """
    resp = client.get("/dashboard/curricula")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_list_curricula_unauthorized_when_session_missing(client):
    """
    If a token is provided but no corresponding session exists,
    return 401 'unauthorized'.
    """
    resp = client.get("/dashboard/curricula?token=non-existent")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "unauthorized"


def test_list_curricula_seeds_mastery_and_returns_curricula(client, db):
    """
    For a normal user with grade_level and concepts for that year:
    - The first call to /dashboard/curricula should trigger automatic
      initialization of user_concept_mastery;
    - The returned items should be the list of curriculum_codes covered
      by the user's mastery set.
    """
    user, token = _create_user_with_session(db, grade_level=5)
    _create_module_and_concepts(db, curriculum="NSW", year=5, n_concepts=2)

    cnt_before = db.execute(
        text("SELECT COUNT(1) FROM user_concept_mastery WHERE user_id=:uid"),
        {"uid": user.id},
    ).scalar()
    assert cnt_before == 0

    resp = client.get("/dashboard/curricula", params={"token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    # Only one curriculum_code here: NSW
    assert data["items"] == ["NSW"]

    cnt_after = db.execute(
        text("SELECT COUNT(1) FROM user_concept_mastery WHERE user_id=:uid"),
        {"uid": user.id},
    ).scalar()
    assert cnt_after == 2  # matches 2 concepts


# =====================================================================
# IV. Integration tests: /dashboard/modules & /dashboard/year_mastery
# =====================================================================

def test_list_modules_returns_zero_mastery_without_attempts(client, db):
    """
    When there are no questions/attempts, module-level mastery should be 0.0.
    """
    user, token = _create_user_with_session(db, grade_level=5)
    module, _ = _create_module_and_concepts(db, curriculum="NSW", year=5, n_concepts=1)

    resp = client.get(
        "/dashboard/modules",
        params={"curriculum": "NSW", "year": 5, "token": token},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    items = data["items"]
    assert len(items) == 1
    item = items[0]
    assert item["module_id"] == module.id
    assert item["module_name"] == module.module_name
    assert item["mastery"] == 0.0


def test_year_mastery_zero_without_attempts(client, db):
    """
    When there are no questions/attempts, overall year mastery should
    also be 0.0.
    """
    user, token = _create_user_with_session(db, grade_level=5)
    _create_module_and_concepts(db, curriculum="NSW", year=5, n_concepts=1)

    resp = client.get(
        "/dashboard/year_mastery",
        params={"curriculum": "NSW", "year": 5, "token": token},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["mastery"] == 0.0


# =====================================================================
# V. Integration tests: /dashboard/concepts
# =====================================================================

def test_list_concepts_returns_concepts_with_default_mastery_and_status(client, db):
    """
    When there are no user_concept_mastery records:
    - /dashboard/concepts should return all concepts under the module;
    - mastery should default to 0.0 and status to 'assessing'.
    """
    user, token = _create_user_with_session(db, grade_level=5)
    module, concepts = _create_module_and_concepts(db, curriculum="NSW", year=5, n_concepts=2)

    resp = client.get(
        "/dashboard/concepts",
        params={"module_id": module.id, "token": token},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    items = data["items"]
    assert len(items) == len(concepts)

    by_id = {item["concept_id"]: item for item in items}
    for c in concepts:
        assert c.id in by_id
        item = by_id[c.id]
        assert item["concept_code"] == c.concept_code
        assert item["topic"] == c.topic
        assert item["mastery"] == 0.0
        assert item["status"] == "assessing"


def test_list_concepts_uses_user_concept_mastery_if_exists(client, db):
    """
    When user_concept_mastery records exist:
    - mastery and status should be taken from that table instead of
      using default values.
    """
    user, token = _create_user_with_session(db, grade_level=5)
    module, concepts = _create_module_and_concepts(db, curriculum="NSW", year=5, n_concepts=1)
    concept = concepts[0]

    # Manually insert a user_concept_mastery record
    db.execute(
        text(
            """
            INSERT INTO user_concept_mastery(user_id, concept_id, mastery, confidence, status, last_practiced_at)
            VALUES (:uid, :cid, :m, NULL, :st, NULL)
            """
        ),
        {"uid": user.id, "cid": concept.id, "m": 0.75, "st": "mastered"},
    )
    db.commit()

    resp = client.get(
        "/dashboard/concepts",
        params={"module_id": module.id, "token": token},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    items = data["items"]
    assert len(items) == 1
    item = items[0]
    assert item["concept_id"] == concept.id
    assert abs(item["mastery"] - 0.75) < 1e-6
    assert item["status"] == "mastered"


# =====================================================================
# VI. Integration tests: /dashboard/logins
# =====================================================================

def test_login_dates_returns_unique_dates_desc(client, db):
    """
    /dashboard/logins should:
    - Return all login dates for this user (unique and in descending order);
    - Provide dates as ISO date strings.
    """
    # Manually create a user and some sessions (grade_level not important here)
    user = _create_user(db, grade_level=5)

    # Three sessions on three different dates
    base_dates = [
        date(2024, 6, 1),
        date(2024, 6, 2),
        date(2024, 6, 3),
    ]

    tokens: list[str] = []
    for i, d in enumerate(base_dates):
        token = f"login-token-{i}"
        sess = UserSession(
            user_id=user.id,
            token=token,
            created_at=datetime(d.year, d.month, d.day, 10, 0, 0),
        )
        db.add(sess)
        tokens.append(token)
    db.commit()

    # Call /dashboard/logins using one of the tokens
    # (the endpoint uses user_id, not the specific token value)
    resp = client.get("/dashboard/logins", params={"token": tokens[0]})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    # Expect the dates list in descending order
    assert data["dates"] == [
        "2024-06-03",
        "2024-06-02",
        "2024-06-01",
    ]