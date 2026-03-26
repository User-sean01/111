from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text
import json

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..models.question import Question


router = APIRouter(prefix="/questions", tags=["questions"])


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


@router.get("")
def list_questions(concept_id: int, limit: int = 10, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    qs = db.query(Question).filter(Question.concept_id == concept_id).limit(limit).all()
    items = []
    for q in qs:
        opts = None
        if q.options_json:
            try:
                parsed = json.loads(q.options_json)
                # Treat an empty object as having no options; Automatically generate True/False options for true_false
                if isinstance(parsed, dict) and len(parsed) > 0:
                    opts = parsed
                else:
                    if (q.question_type or '').lower() == 'true_false':
                        opts = {"True": "True", "False": "False"}
                    else:
                        opts = None
            except Exception:
                # Rollback: If parsing is not possible, handle it as no option
                if (q.question_type or '').lower() == 'true_false':
                    opts = {"True": "True", "False": "False"}
                else:
                    opts = None
        else:
            # New Addition: When there is no options_json, if it is a True or False question, the True/False option will be automatically supplemented
            if (q.question_type or '').lower() == 'true_false':
                opts = {"True": "True", "False": "False"}
            else:
                opts = None
            
        # Get Conceptual Information
        c = db.execute(text("SELECT concept_code, topic FROM concepts WHERE id=:id"), {"id": q.concept_id}).mappings().first()
    has_img = bool(getattr(q, "image_data", None)) and int(getattr(q, "generate_diagram", 0) or 0) == 1
    items.append({
            "question_id": q.id,
            "type": q.question_type,
            "difficulty": q.difficulty,
            "text": q.question_text,
            "options": opts,
            "concept_id": q.concept_id,
            "concept_code": c["concept_code"] if c else None,
            "topic": c["topic"] if c else None,
        "learning_objective": q.learning_objective,
        "generate_diagram": q.generate_diagram,
        "has_image": has_img,
        })
    return {"ok": True, "items": items}


@router.get("/{question_id}/image")
def get_question_image(
    question_id: int,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db)
):
    """Return the binary of the question image, support <img src> direct link (query? Is available) token=...  Pass in JWT."""
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")

    q = db.query(Question).filter(Question.id == question_id).first()
    if not q or not getattr(q, "image_data", None):
        raise HTTPException(status_code=404, detail="image not found")

    data = bytes(q.image_data)
    # Simple MIME recognition based on magic numbers
    mime = "image/png"
    if len(data) >= 4:
        b0, b1, b2, b3 = data[0], data[1], data[2], data[3]
        if b0 == 0xFF and b1 == 0xD8:
            mime = "image/jpeg"
        elif b0 == 0x89 and b1 == 0x50 and b2 == 0x4E and b3 == 0x47:
            mime = "image/png"
        elif b0 == 0x47 and b1 == 0x49 and b2 == 0x46:
            mime = "image/gif"
        elif b0 == 0x52 and b1 == 0x49 and b2 == 0x46 and b3 == 0x46 and b"WEBP" in data[:16]:
            mime = "image/webp"

    return Response(content=data, media_type=mime)


