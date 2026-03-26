from __future__ import annotations

from typing import Tuple

import pytest
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.routers import profile as profile_router
from app.models.user import User
from app.models.profile import UserProfile
from app.models.session import Session as UserSession


# =====================================================================
# Local db fixture for this file: clean user / user_profiles / sessions
# before each test
# =====================================================================

@pytest.fixture
def db():
    """
    Integration-test setup: give each test a clean DB Session.
    Only clears the profile-related tables to avoid interfering with other tests.
    """
    session = SessionLocal()

    # Deletion order: child tables -> parent tables to avoid FK issues
    for model in (UserProfile, UserSession, User):
        try:
            session.query(model).delete()
        except Exception:
            pass

    session.commit()

    try:
        yield session
    finally:
        session.close()


# =====================================================================
#                I. Unit tests: _jwt_from_header logic
# =====================================================================

def test_jwt_from_header_prefers_token_param():
    """
    Unit test: when both token param and Authorization are present,
    token param should take precedence.
    """
    jwt = profile_router._jwt_from_header(
        authorization="Bearer should-be-ignored",
        token="token-param-value",
    )
    assert jwt == "token-param-value"


def test_jwt_from_header_extracts_bearer_from_authorization():
    """
    Unit test: when only Authorization: Bearer xxx is provided,
    token should be correctly extracted from the header.
    """
    jwt = profile_router._jwt_from_header(
        authorization="Bearer abc.def.ghi",
        token=None,
    )
    assert jwt == "abc.def.ghi"


def test_jwt_from_header_raises_when_missing_both():
    """
    Unit test: if neither token param nor a valid Authorization header is provided,
    raise 401 'token required'.
    """
    with pytest.raises(HTTPException) as exc_info:
        profile_router._jwt_from_header(
            authorization=None,
            token=None,
        )

    err = exc_info.value
    assert err.status_code == 401
    assert err.detail == "token required"


def test_jwt_from_header_raises_when_header_malformed():
    """
    Unit test: when Authorization format is invalid (not 'Bearer xxx'),
    it is treated as missing token.
    """
    with pytest.raises(HTTPException) as exc_info:
        profile_router._jwt_from_header(
            authorization="Basic xxxxxx",
            token=None,
        )

    err = exc_info.value
    assert err.status_code == 401
    assert err.detail == "token required"


# =====================================================================
#        II. Integration helpers: create User + UserSession
# =====================================================================

def _create_user_with_session(
    db: Session,
    email: str = "user@example.com",
    username: str | None = "user",
    age: int | None = 12,
    grade_level: int | None = 5,
) -> Tuple[User, str]:
    """
    Create a User + UserSession in the test database and return (user, token).

    Note: in this setup User.id is not autoincrement, so we generate it as max(id) + 1.
    """
    max_id = db.query(func.max(User.id)).scalar()
    next_id = (max_id or 0) + 1

    user = User(
        id=next_id,
        email=email,
        username=username,
        password_hash="dummy-hash",  # no real password needed in tests
        age=age,
        grade_level=grade_level,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = f"test-token-{user.id}"
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()

    return user, token


# =====================================================================
#            III. Integration tests: GET /profile scenarios
# =====================================================================

def test_get_profile_requires_token(client):
    """
    Integration test: calling /profile without token / Authorization
    should return 401 'token required'.
    """
    resp = client.get("/profile")
    assert resp.status_code == 401
    body = resp.json()
    assert body["detail"] == "token required"


def test_get_profile_unauthorized_when_session_missing(client):
    """
    Integration test: token is provided but no matching UserSession
    → 401 'unauthorized'.
    """
    resp = client.get("/profile?token=non-existent-token")
    assert resp.status_code == 401
    body = resp.json()
    assert body["detail"] == "unauthorized"


def test_get_profile_uses_user_fields_when_no_userprofile(client, db):
    """
    Integration test: User + Session exist, but no UserProfile record.
    The returned profile should read directly from the User table, with school=None.
    """
    user, token = _create_user_with_session(
        db,
        email="profile@example.com",
        username="profile-user",
        age=15,
        grade_level=8,
    )

    resp = client.get(f"/profile?token={token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    profile = data["profile"]
    assert profile["email"] == user.email
    assert profile["username"] == user.username
    assert profile["age"] == user.age
    assert profile["grade_level"] == user.grade_level
    assert profile["school"] is None


def test_get_profile_prefers_userprofile_over_user(client, db):
    """
    Integration test: when a UserProfile exists:
    - username/email/age/grade_level are overridden by non-null values
      from UserProfile;
    - school comes only from UserProfile.
    """
    user, token = _create_user_with_session(
        db,
        email="user@example.com",
        username="user-name",
        age=10,
        grade_level=4,
    )

    # Create a UserProfile that overrides some fields
    prof = UserProfile(
        user_id=user.id,
        username="profile-name",
        email="profile@example.com",
        age=13,
        grade_level=6,
        school="Test High School",
    )
    db.add(prof)
    db.commit()

    resp = client.get(f"/profile?token={token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    profile = data["profile"]
    # Values from UserProfile
    assert profile["username"] == "profile-name"
    assert profile["email"] == "profile@example.com"
    assert profile["age"] == 13
    assert profile["grade_level"] == 6
    assert profile["school"] == "Test High School"


def test_get_profile_with_authorization_header(client, db):
    """
    Integration test: using Authorization: Bearer <token> should also
    successfully retrieve the profile, exercising the header branch of
    _jwt_from_header.
    """
    user, token = _create_user_with_session(
        db,
        email="header@example.com",
        username="header-user",
        age=11,
        grade_level=5,
    )

    resp = client.get(
        "/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    profile = data["profile"]
    assert profile["email"] == user.email
    assert profile["username"] == user.username


# =====================================================================
#            IV. Integration tests: PUT /profile update logic
# =====================================================================

def test_update_profile_creates_userprofile_and_updates_user(client, db):
    """
    Integration test:
    - For a user without an existing UserProfile, calling PUT /profile
      should create a new UserProfile record;
    - username / age / grade_level are updated on both User and UserProfile;
    - email is only updated on UserProfile (User.email remains unchanged);
    - school is stored in UserProfile.
    """
    user, token = _create_user_with_session(
        db,
        email="original@example.com",
        username="old-name",
        age=10,
        grade_level=4,
    )

    payload = {
        "username": "new-name",
        "email": "profile@example.com",
        "age": 13,
        "grade_level": 6,
        "school": "Test High School",
    }

    resp = client.put(f"/profile?token={token}", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True

    # Reload from DB
    db.refresh(user)
    prof = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    assert prof is not None

    # User gets updated (except email)
    assert user.username == "new-name"
    assert user.age == 13
    assert user.grade_level == 6
    assert user.email == "original@example.com"  # not changed by update_profile

    # UserProfile fields
    assert prof.username == "new-name"
    assert prof.email == "profile@example.com"
    assert prof.age == 13
    assert prof.grade_level == 6
    assert prof.school == "Test High School"


def test_update_profile_requires_token(client):
    """
    Integration test: calling PUT /profile without token also goes
    through _jwt_from_header and returns 401 'token required'.
    """
    resp = client.put("/profile", json={})
    assert resp.status_code == 401
    body = resp.json()
    assert body["detail"] == "token required"


def test_update_profile_unauthorized_when_session_missing(client, db):
    """
    Integration test: PUT /profile with a token but no matching Session
    → 401 'unauthorized'.
    """
    resp = client.put("/profile?token=non-existent", json={"username": "x"})
    assert resp.status_code == 401
    body = resp.json()
    assert body["detail"] == "unauthorized"