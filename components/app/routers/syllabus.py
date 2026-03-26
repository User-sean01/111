from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.auth import get_user_id
from ..core.db import SessionLocal
from ..services.syllabus_context import (
    SyllabusError,
    build_stream_tree,
    get_syllabus_options,
    get_syllabus_settings,
    save_syllabus_settings,
)

router = APIRouter(prefix="/syllabus", tags=["syllabus"])


def _handle_syllabus_error(exc: SyllabusError) -> None:
    """Translate domain exceptions into HTTP responses."""
    raise HTTPException(status_code=exc.status_code, detail=str(exc))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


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
    user_id = get_user_id(db, authorization, token)
    try:
        return get_syllabus_settings(db, user_id)
    except SyllabusError as exc:
        _handle_syllabus_error(exc)


@router.put("/settings")
def save_settings(
    payload: SyllabusSettingsIn,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = get_user_id(db, authorization, token)
    try:
        return save_syllabus_settings(
            db=db,
            user_id=user_id,
            curriculum_id=payload.curriculum_id,
            year_level_id=payload.year_level_id,
            stream_id=payload.stream_id,
            subject_code=payload.subject_code,
            syllabus_version=payload.syllabus_version,
        )
    except SyllabusError as exc:
        _handle_syllabus_error(exc)


@router.get("/options")
def get_options(
    curriculum_id: int | None = None,
    year_level_id: int | None = None,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    get_user_id(db, authorization, token)
    try:
        return get_syllabus_options(db, curriculum_id=curriculum_id, year_level_id=year_level_id)
    except SyllabusError as exc:
        _handle_syllabus_error(exc)


@router.get("/stream-tree")
def get_stream_tree(
    stream_id: int | None = None,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = get_user_id(db, authorization, token)
    try:
        return build_stream_tree(db, user_id=user_id, stream_id=stream_id)
    except SyllabusError as exc:
        _handle_syllabus_error(exc)
