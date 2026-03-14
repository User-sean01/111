from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.db import SessionLocal
from ..models.user import User
from ..models.profile import UserProfile
from ..models.session import Session as UserSession


router = APIRouter(prefix="/profile", tags=["profile"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class ProfileUpdateIn(BaseModel):
    username: str | None = None
    email: str | None = None
    age: int | None = None
    grade_level: int | None = None
    school: str | None = None


def _jwt_from_header(authorization: str | None, token: str | None) -> str:
    if token:
        return token
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    raise HTTPException(status_code=401, detail="token required")


@router.get("")
def get_profile(authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt_from_header(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    user = db.query(User).get(sess.user_id)
    prof = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    data = {
        "username": (prof.username if prof and prof.username is not None else user.username),
        "email": (prof.email if prof and prof.email is not None else user.email),
        "age": (prof.age if prof and prof.age is not None else user.age),
        "grade_level": (prof.grade_level if prof and prof.grade_level is not None else user.grade_level),
        "school": (prof.school if prof else None)
    }
    return {"ok": True, "profile": data}


@router.put("")
def update_profile(payload: ProfileUpdateIn, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt_from_header(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    user = db.query(User).get(sess.user_id)
    prof = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if not prof:
        prof = UserProfile(user_id=user.id)
        db.add(prof)
    if payload.username is not None:
        prof.username = payload.username
        user.username = payload.username or user.username
    if payload.email is not None:
        prof.email = payload.email
    if payload.age is not None:
        prof.age = payload.age
        user.age = payload.age
    if payload.grade_level is not None:
        prof.grade_level = payload.grade_level
        user.grade_level = payload.grade_level
    if payload.school is not None:
        prof.school = payload.school
    db.commit()
    return {"ok": True}


