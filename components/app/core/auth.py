"""Shared authentication helpers used by multiple routers."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models.session import Session as UserSession


def extract_jwt(authorization: str | None, token: str | None) -> str:
    """Return the JWT string from either a query param or Authorization header.

    Raises HTTPException(401) when neither source provides a token.
    """
    if token:
        return token
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    raise HTTPException(status_code=401, detail="token required")


def extract_jwt_optional(authorization: str | None, token: str | None) -> str | None:
    """Return the JWT string if available, or None for guest/unauthenticated requests."""
    if token:
        return token
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    return None


def get_user_id(db: Session, authorization: str | None, token: str | None) -> int:
    """Resolve a required user id from the JWT. Raises HTTPException(401) on failure."""
    jwt = extract_jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    return int(sess.user_id)


def get_optional_user_id(db: Session, authorization: str | None, token: str | None) -> int | None:
    """Resolve a user id if a valid JWT is present, otherwise return None."""
    jwt = extract_jwt_optional(authorization, token)
    if not jwt:
        return None
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        return None
    return int(sess.user_id)
