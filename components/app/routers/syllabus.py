from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..services.syllabus_context import (
    build_stream_tree,
    get_syllabus_options,
    get_syllabus_settings,
    save_syllabus_settings,
)

router = APIRouter(prefix="/syllabus", tags=["syllabus"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _jwt(authorization: str | None, token: str | None) -> str:
    if token:
        return token
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    raise HTTPException(status_code=401, detail="token required")


def _get_user_id(db: Session, authorization: str | None, token: str | None) -> int:
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    return int(sess.user_id)


class SyllabusSettingsIn(BaseModel):
    curriculum_id: int
    year_level_id: int
    stream_id: int | None = None
    subject_code: str | None = None
    syllabus_version: str | None = None


@router.get("/settings")
def get_settings(
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = _get_user_id(db, authorization, token)
    return get_syllabus_settings(db, user_id)


@router.put("/settings")
def save_settings(
    payload: SyllabusSettingsIn,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = _get_user_id(db, authorization, token)
    return save_syllabus_settings(
        db=db,
        user_id=user_id,
        curriculum_id=payload.curriculum_id,
        year_level_id=payload.year_level_id,
        stream_id=payload.stream_id,
        subject_code=payload.subject_code,
        syllabus_version=payload.syllabus_version,
    )


@router.get("/options")
def get_options(
    curriculum_id: int | None = None,
    year_level_id: int | None = None,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    _get_user_id(db, authorization, token)
    return get_syllabus_options(db, curriculum_id=curriculum_id, year_level_id=year_level_id)


@router.get("/stream-tree")
def get_stream_tree(
    stream_id: int | None = None,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = _get_user_id(db, authorization, token)
    return build_stream_tree(db, user_id=user_id, stream_id=stream_id)
