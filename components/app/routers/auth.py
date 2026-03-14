from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from sqlalchemy import desc
import hashlib, os, random
from datetime import datetime, timedelta

from ..core.db import SessionLocal, init_db
from ..models.user import User
from ..models.session import Session as UserSession
from ..models.email_verification import EmailVerification
from ..core.mailer import mailer


router = APIRouter(prefix="/auth", tags=["auth"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class RegisterIn(BaseModel):
    email: EmailStr
    password: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str


def _hash(p: str) -> str:
    return hashlib.sha256(p.encode()).hexdigest()


def _now() -> datetime:
    return datetime.utcnow()


def _generate_code() -> str:
    return f"{random.randint(0, 999999):06d}"


def _send_otp(email: str, code: str) -> None:
    subject = "Your AI Maths Tutor verification code"
    body = (
        f"Your verification code is: {code}\n\n"
        f"This code will expire in 10 minutes.\n"
        f"If you did not request this, you can ignore this email."
    )
    mailer.send_text(email, subject, body)


def _is_user_verified(db: Session, user_id: int) -> bool:
    rec = (
        db.query(EmailVerification)
        .filter(
            EmailVerification.user_id == user_id,
            EmailVerification.consumed_at.isnot(None),
        )
        .first()
    )
    return rec is not None

OTP_TTL_MIN = 10
RESEND_COOLDOWN_SEC = 60

@router.post("/register", summary="(alias) request code")
@router.post("/register/request-code", summary="Apply for an email verification code")
def register_request_code(payload: RegisterIn, db: Session = Depends(get_db)):
    init_db()
    user = db.query(User).filter(User.email == payload.email).first()
    if user and _is_user_verified(db, user.id):
        raise HTTPException(status_code=400, detail="email exists")
    if not user:
        # Initial registration: Age will no longer be collected. If the username is blank, email will be used as the bottom line
        user = User(email=payload.email, password_hash=_hash(payload.password), username=payload.email)
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        # Not verified yet. Password update is allowed
        user.password_hash = _hash(payload.password)
        db.commit()

    # Throttling: Do not resend within 60 seconds
    last_code = (
        db.query(EmailVerification)
        .filter(EmailVerification.user_id == user.id)
        .order_by(desc(EmailVerification.created_at))
        .first()
    )
    if last_code and (last_code.created_at + timedelta(seconds=RESEND_COOLDOWN_SEC) > _now()):
        raise HTTPException(status_code=429, detail="too many requests; try later")

    code = _generate_code()
    ev = EmailVerification(
        user_id=user.id,
        code=code,
        created_at=_now(),
        expires_at=_now() + timedelta(minutes=OTP_TTL_MIN),
    )
    db.add(ev)
    db.commit()
    _send_otp(user.email, code)
    return {"ok": True, "pending_user_id": user.id}


class VerifyIn(BaseModel):
    email: EmailStr
    code: str


@router.post("/register/verify-code", summary="Verify the email verification code and complete the registration")
def register_verify_code(payload: VerifyIn, db: Session = Depends(get_db)):
    init_db()
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="user not found")
    # Find the most recent verification code that has not been consumed and has not expired

    ev = (
        db.query(EmailVerification)
        .filter(
            EmailVerification.user_id == user.id,
            EmailVerification.consumed_at.is_(None),
            EmailVerification.expires_at > _now(),
        )
        .order_by(desc(EmailVerification.created_at))
        .first()
    )
    if not ev or ev.code != payload.code:
        raise HTTPException(status_code=400, detail="invalid or expired code")
    ev.consumed_at = _now()
    db.commit()

    # Auto-Login: Generate session and return jwt
    token = hashlib.sha256(f"{user.id}:{os.urandom(16).hex()}".encode()).hexdigest()
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()
    return {"ok": True, "jwt": token}


class ResendIn(BaseModel):
    email: EmailStr


@router.post("/register/resend-code", summary="Resend the email verification code")
def register_resend_code(payload: ResendIn, db: Session = Depends(get_db)):
    email = payload.email
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="user not found")
    if _is_user_verified(db, user.id):
        raise HTTPException(status_code=400, detail="already verified")
    last = (
        db.query(EmailVerification)
        .filter(EmailVerification.user_id == user.id)
        .order_by(desc(EmailVerification.created_at))
        .first()
    )
    if last and (last.created_at + timedelta(seconds=RESEND_COOLDOWN_SEC) > _now()):
        raise HTTPException(status_code=429, detail="too many requests; try later")
    code = _generate_code()
    ev = EmailVerification(
        user_id=user.id,
        code=code,
        created_at=_now(),
        expires_at=_now() + timedelta(minutes=OTP_TTL_MIN),
    )
    db.add(ev)
    db.commit()
    _send_otp(user.email, code)
    return {"ok": True}


@router.post("/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    init_db()
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=401, detail="invalid credentials")
    pwd_hash = _hash(payload.password)
    if user.password_hash != pwd_hash:
        raise HTTPException(status_code=401, detail="invalid credentials")
    if not _is_user_verified(db, user.id):
        raise HTTPException(status_code=403, detail="email not verified")
    token = hashlib.sha256(f"{user.id}:{os.urandom(16).hex()}".encode()).hexdigest()
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()
    return {"ok": True, "jwt": token}


@router.get("/me")
def me(token: str | None = None, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    init_db()
    jwt = token
    if not jwt and authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            jwt = parts[1]
    if not jwt:
        raise HTTPException(status_code=401, detail="token required")
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    user = db.query(User).get(sess.user_id)
    return {"ok": True, "profile": {"email": user.email, "age": user.age, "username": user.username, "grade_level": user.grade_level}}


