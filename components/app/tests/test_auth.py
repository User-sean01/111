from __future__ import annotations
from datetime import datetime, timedelta
import hashlib
from sqlalchemy.orm import Session
from app.routers import auth
from app.models.user import User
from app.models.session import Session as UserSession
from app.models.email_verification import EmailVerification

# ==========================================================
# Utility function: create a user (User.id is auto-incremented by DB)
# ==========================================================


def create_user(db: Session, email: str, password: str, verified: bool = False) -> User:
    """
    Helper: create a user in the test DB.
    - Relies on the database auto-increment primary key to generate id
    - When verified=True, insert a consumed EmailVerification record
    """
    user = User(
        email=email,
        username=email,
        password_hash=auth._hash(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    if verified:
        now = datetime.utcnow()
        ev = EmailVerification(
            user_id=user.id,
            code="123456",
            created_at=now,
            expires_at=now + timedelta(minutes=auth.OTP_TTL_MIN),
            consumed_at=now,
        )
        db.add(ev)
        db.commit()

    return user


# ==========================================================
# I. Unit tests for helper functions: _hash / _generate_code / _is_user_verified
# ==========================================================


def test_hash_is_deterministic():
    """
    _hash: same input → same output; different inputs → different outputs.
    """
    h1 = auth._hash("Password123")
    h2 = auth._hash("Password123")
    h3 = auth._hash("OtherPassword")

    assert h1 == h2
    assert h1 != h3
    # sha256 produces hex digest length 64
    assert len(h1) == 64
    assert all(c in "0123456789abcdef" for c in h1)


def test_generate_code_is_6_digit_string():
    """
    _generate_code returns a 6-digit numeric string (including leading zeros).
    """
    code = auth._generate_code()
    assert isinstance(code, str)
    assert len(code) == 6
    assert code.isdigit()


def test_is_user_verified_false_when_no_consumed_record(db: Session):
    """
    User has no record with non-null consumed_at → False.
    """
    user = create_user(db, "u1@example.com", "Password123", verified=False)
    assert auth._is_user_verified(db, user.id) is False

    # Even if there is a verification record, if consumed_at is None → still False
    now = datetime.utcnow()
    ev = EmailVerification(
        user_id=user.id,
        code="000111",
        created_at=now,
        expires_at=now + timedelta(minutes=auth.OTP_TTL_MIN),
        consumed_at=None,
    )
    db.add(ev)
    db.commit()

    assert auth._is_user_verified(db, user.id) is False


def test_is_user_verified_true_when_consumed_record_exists(db: Session):
    """
    As long as there is at least one record whose consumed_at is not null → True.
    """
    user = create_user(db, "u2@example.com", "Password123", verified=False)

    now = datetime.utcnow()
    ev = EmailVerification(
        user_id=user.id,
        code="123456",
        created_at=now,
        expires_at=now + timedelta(minutes=auth.OTP_TTL_MIN),
        consumed_at=now,
    )
    db.add(ev)
    db.commit()

    assert auth._is_user_verified(db, user.id) is True


# ==========================================================
# II. /auth/register/request-code — request verification code for registration
# ==========================================================


def test_register_request_code_creates_user_and_sends_email(client, db, monkeypatch):
    """
    First-time registration:
    - Create User
    - Create EmailVerification
    - Call _send_otp (fake it with monkeypatch)
    """
    sent: dict = {}

    def fake_send_otp(email: str, code: str):
        # Simulate _send_otp behavior, record information we care about
        sent["to"] = email
        sent["code"] = code
        sent["body"] = f"Your verification code is: {code}"

    # Fix verification code to make assertions easier
    monkeypatch.setattr(auth, "_send_otp", fake_send_otp)
    monkeypatch.setattr(auth, "_generate_code", lambda: "654321")

    resp = client.post(
        "/auth/register/request-code",
        json={"email": "register@example.com", "password": "Password123"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    pending_user_id = data["pending_user_id"]

    user = db.query(User).filter_by(email="register@example.com").first()
    assert user is not None
    assert user.id == pending_user_id
    assert user.username == "register@example.com"

    ev = (
        db.query(EmailVerification)
        .filter(EmailVerification.user_id == user.id)
        .order_by(EmailVerification.created_at.desc())
        .first()
    )
    assert ev is not None
    assert ev.code == "654321"

    # _send_otp must have been called
    assert sent["to"] == "register@example.com"
    assert sent["code"] == "654321"
    assert "verification code" in sent["body"].lower()
    assert "654321" in sent["body"]


def test_register_request_code_rejects_existing_verified_email(client, db):
    """
    Email already registered and verified → 400 'email exists'.
    """
    user = create_user(db, "dup@example.com", "Password123", verified=True)

    resp = client.post(
        "/auth/register/request-code",
        json={"email": user.email, "password": "NewPassword123"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "email exists"


def test_register_request_code_throttled_within_cooldown(client, db, monkeypatch):
    """
    Same email requesting again within RESEND_COOLDOWN_SEC → 429.
    Use monkeypatch to fix _now to a constant time.
    """
    base_time = datetime(2024, 1, 1, 0, 0, 0)

    monkeypatch.setattr(auth, "_now", lambda: base_time)
    monkeypatch.setattr(auth, "_generate_code", lambda: "111222")
    # Here we only care about throttling behavior; email content is irrelevant
    monkeypatch.setattr(auth, "_send_otp", lambda *args, **kwargs: None)

    email = "cooldown@example.com"

    # First request is normal
    resp1 = client.post(
        "/auth/register/request-code",
        json={"email": email, "password": "P1"},
    )
    assert resp1.status_code == 200

    # Second request still at base_time, so created_at + cooldown > base_time → throttled
    resp2 = client.post(
        "/auth/register/request-code",
        json={"email": email, "password": "P2"},
    )
    assert resp2.status_code == 429
    assert resp2.json()["detail"].startswith("too many requests")


# ==========================================================
# III. /auth/register/verify-code — verify code and auto login
# ==========================================================


def test_register_verify_code_success(client, db, monkeypatch):
    """
    Correct code + not expired:
    - consumed_at is set
    - session is created automatically and jwt is returned
    """
    email = "verify@example.com"
    password = "Password123"
    user = create_user(db, email, password, verified=False)

    now = datetime.utcnow()
    code = "888999"
    ev = EmailVerification(
        user_id=user.id,
        code=code,
        created_at=now,
        expires_at=now + timedelta(minutes=auth.OTP_TTL_MIN),
        consumed_at=None,
    )
    db.add(ev)
    db.commit()

    monkeypatch.setattr(auth, "_now", lambda: now)

    resp = client.post(
        "/auth/register/verify-code",
        json={"email": email, "code": code},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert "jwt" in data

    # Verification code has been consumed
    ev_ref = db.query(EmailVerification).filter_by(id=ev.id).first()
    assert ev_ref is not None
    assert ev_ref.consumed_at is not None

    # Session has been created
    token = data["jwt"]
    sess = db.query(UserSession).filter_by(token=token).first()
    assert sess is not None
    assert sess.user_id == user.id


def test_register_verify_code_invalid_code(client, db, monkeypatch):
    """
    Code mismatch → 400 'invalid or expired code'.
    """
    email = "wrongcode@example.com"
    user = create_user(db, email, "Password123", verified=False)

    now = datetime.utcnow()
    ev = EmailVerification(
        user_id=user.id,
        code="000111",
        created_at=now,
        expires_at=now + timedelta(minutes=auth.OTP_TTL_MIN),
        consumed_at=None,
    )
    db.add(ev)
    db.commit()

    monkeypatch.setattr(auth, "_now", lambda: now)

    resp = client.post(
        "/auth/register/verify-code",
        json={"email": email, "code": "999000"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "invalid or expired code"


def test_register_verify_code_expired(client, db, monkeypatch):
    """
    Verification code expired → 400 'invalid or expired code'.
    """
    email = "expired@example.com"
    user = create_user(db, email, "Password123", verified=False)

    base_time = datetime(2024, 1, 1, 0, 0, 0)
    ev = EmailVerification(
        user_id=user.id,
        code="123123",
        created_at=base_time,
        expires_at=base_time + timedelta(minutes=auth.OTP_TTL_MIN),
        consumed_at=None,
    )
    db.add(ev)
    db.commit()

    # Current time is later than expires_at
    monkeypatch.setattr(
        auth,
        "_now",
        lambda: base_time + timedelta(minutes=auth.OTP_TTL_MIN + 1),
    )

    resp = client.post(
        "/auth/register/verify-code",
        json={"email": email, "code": "123123"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "invalid or expired code"


# ==========================================================
# IV. /auth/register/resend-code — resend verification code
# ==========================================================


def test_register_resend_code_user_not_found(client):
    resp = client.post("/auth/register/resend-code", json={"email": "nope@example.com"})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "user not found"


def test_register_resend_code_already_verified(client, db):
    user = create_user(db, "verified@example.com", "Password123", verified=True)

    resp = client.post(
        "/auth/register/resend-code",
        json={"email": user.email},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "already verified"


def test_register_resend_code_success_and_throttling(client, db, monkeypatch):
    """
    For an unverified user:
    - First resend succeeds;
    - Second resend within cooldown → 429.
    """
    email = "resend@example.com"
    user = create_user(db, email, "Password123", verified=False)

    base_time = datetime(2024, 2, 1, 0, 0, 0)
    monkeypatch.setattr(auth, "_now", lambda: base_time)
    monkeypatch.setattr(auth, "_generate_code", lambda: "222333")

    sent_codes: list[tuple[str, str]] = []

    def fake_send_otp(e: str, code: str):
        sent_codes.append((e, code))

    monkeypatch.setattr(auth, "_send_otp", fake_send_otp)

    # First resend
    resp1 = client.post("/auth/register/resend-code", json={"email": email})
    assert resp1.status_code == 200
    assert resp1.json()["ok"] is True
    assert len(sent_codes) == 1
    assert sent_codes[0][0] == email
    assert sent_codes[0][1] == "222333"

    # Second resend at same base_time → throttled, no new email
    resp2 = client.post("/auth/register/resend-code", json={"email": email})
    assert resp2.status_code == 429
    assert resp2.json()["detail"].startswith("too many requests")
    assert len(sent_codes) == 1  # still only sent once


# ==========================================================
# V. /auth/login — login
# ==========================================================


def test_login_unknown_email(client, db):
    resp = client.post(
        "/auth/login",
        json={"email": "no_user@example.com", "password": "Password123"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "invalid credentials"


def test_login_wrong_password(client, db):
    create_user(db, email="test@example.com", password="correct-password", verified=True)

    resp = client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "wrong-password"},
    )

    assert resp.status_code == 401
    body = resp.json()
    assert body["detail"] == "invalid credentials"


def test_login_unverified_user_forbidden(client, db):
    create_user(db, email="test@example.com", password="Password123", verified=False)

    resp = client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "Password123"},
    )

    assert resp.status_code == 403
    body = resp.json()
    assert body["detail"] == "email not verified"


def test_login_success_for_verified_user(client, db):
    user = create_user(db, email="test@example.com", password="Password123", verified=True)

    resp = client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "Password123"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert "jwt" in data

    token = data["jwt"]
    sess = db.query(UserSession).filter(UserSession.token == token).first()
    assert sess is not None
    assert sess.user_id == user.id


# ==========================================================
# VI. /auth/me — current user info
# ==========================================================


def test_me_requires_token(client):
    """
    Without token and without Authorization header → 401 'token required'.
    """
    resp = client.get("/auth/me")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_me_unauthorized_when_session_missing(client):
    """
    Token not found in sessions table → 401 'unauthorized'.
    """
    resp = client.get("/auth/me?token=non-existent")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "unauthorized"


def test_me_with_valid_token(client, db):
    """
    Manually insert user + session, then call /auth/me with token.
    """
    user = create_user(db, email="me@example.com", password="Password123", verified=True)

    token = hashlib.sha256(f"{user.id}:dummy".encode()).hexdigest()
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()

    resp = client.get(f"/auth/me?token={token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    profile = data["profile"]

    assert profile["email"] == user.email
    assert profile["username"] == user.username
    # These fields are allowed to be None, but keys must exist
    assert "age" in profile
    assert "grade_level" in profile