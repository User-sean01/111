from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import Any, Dict, List
import json
from datetime import datetime, timedelta

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..models.practice_history import PracticeHistory


router = APIRouter(prefix="/practice_history", tags=["practice_history"])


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


@router.post("")
def create_practice_history(
    payload: Dict[str, Any],
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db)
):
    """Save a practice result report.
    Expected payload example:
    {
      "module_id": 123,
      "worksheet_id": "u_m_hash",
      "curriculum": "AC",  # optional
      "year": 6,             # optional
      "correct_count": 10,
      "total_count": 12,
      "score_percentage": 83,
      "time_ms": 123456,     # optional
      "items": [ { "question_id": 1, "user_answer": "A", "is_correct": true, ... }, ... ]
    }
    """
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")

    try:
        items = payload.get("items")
        result_json = json.dumps(items) if items is not None else None

        rec = PracticeHistory(
            user_id=sess.user_id,
            module_id=payload.get("module_id"),
            worksheet_id=payload.get("worksheet_id"),
            curriculum=payload.get("curriculum"),
            year=payload.get("year"),
            correct_count=int(payload.get("correct_count") or 0),
            total_count=int(payload.get("total_count") or 0),
            score_percentage=int(payload.get("score_percentage") or 0),
            time_ms=payload.get("time_ms"),
            result_json=result_json,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)

        return {"ok": True, "id": rec.id}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"failed to save practice history: {str(e)}")


@router.get("")
def list_practice_history(
    limit: int = 20,
    offset: int = 0,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db)
):
    """List the practice report history (summary) of the current user."""
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")

    q = (
        db.query(PracticeHistory)
        .filter(PracticeHistory.user_id == sess.user_id)
        .order_by(PracticeHistory.created_at.desc())
        .offset(offset).limit(limit)
        .all()
    )

    items: List[Dict[str, Any]] = []
    for r in q:
        # Get the module name
        m = db.execute(text("SELECT module_name FROM modules WHERE id=:id"), {"id": r.module_id}).mappings().first() if r.module_id else None
        items.append({
            "id": r.id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "module_id": r.module_id,
            "module_name": m["module_name"] if m else None,
            "worksheet_id": r.worksheet_id,
            "curriculum": r.curriculum,
            "year": r.year,
            "correct_count": r.correct_count,
            "total_count": r.total_count,
            "score_percentage": r.score_percentage,
            "time_ms": r.time_ms,
        })

    return {"ok": True, "items": items}


@router.get("/{history_id}")
def get_practice_history(
    history_id: int,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db)
):
    """Get the complete details of a certain practice report (including the breakdown of the questions)"""
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")

    rec = db.query(PracticeHistory).filter(PracticeHistory.id == history_id, PracticeHistory.user_id == sess.user_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="not found")

    try:
        details = json.loads(rec.result_json) if rec.result_json else None
    except Exception:
        details = None

    # Include module names
    m = db.execute(text("SELECT module_name FROM modules WHERE id=:id"), {"id": rec.module_id}).mappings().first() if rec.module_id else None

    return {
        "ok": True,
        "item": {
            "id": rec.id,
            "created_at": rec.created_at.isoformat() if rec.created_at else None,
            "module_id": rec.module_id,
            "module_name": m["module_name"] if m else None,
            "worksheet_id": rec.worksheet_id,
            "curriculum": rec.curriculum,
            "year": rec.year,
            "correct_count": rec.correct_count,
            "total_count": rec.total_count,
            "score_percentage": rec.score_percentage,
            "time_ms": rec.time_ms,
            "items": details,
        }
    }


@router.delete("/{history_id}")
def delete_practice_history(
    history_id: int,
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db)
) -> Dict[str, bool]:
    """
    Deletes a specific practice history record and all associated attempts.
    """
    try:
        jwt = _jwt(authorization, token)
        session = db.query(UserSession).filter(UserSession.token == jwt).first()
        if not session:
            raise HTTPException(status_code=401, detail="Invalid token")
        user_id = session.user_id

        # 1. Search for the practice history to be deleted and verify ownership (with necessary fields)
        history_to_delete_query = text("""
            SELECT id, worksheet_id, result_json, created_at, time_ms FROM practice_history 
            WHERE id = :history_id AND user_id = :user_id
        """)
        history_record = db.execute(history_to_delete_query, {"history_id": history_id, "user_id": user_id}).mappings().first()

        if not history_record:
            raise HTTPException(status_code=404, detail="Practice history not found or you do not have permission to delete it.")

        # Parse the collection of questions and the time window (attempts have no worksheet_id column)
        created_at: datetime | None = history_record.get("created_at")
        time_ms = history_record.get("time_ms") or 0
        qids: List[int] = []
        try:
            items = json.loads(history_record.get("result_json") or "null")
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict) and it.get("question_id") is not None:
                        try:
                            qids.append(int(it.get("question_id")))
                        except Exception:
                            pass
        except Exception:
            qids = []

        # 2. Delete all related answer records (attempts) : by question set + time window limit
        if qids:
            if created_at and isinstance(created_at, datetime):
                duration = timedelta(milliseconds=int(time_ms)) if time_ms else timedelta(hours=2)
                start_time = created_at - duration - timedelta(seconds=60)
                end_time = created_at + timedelta(seconds=60)
            else:
                # Rollback Window (Rarely used)
                start_time = datetime.utcnow() - timedelta(minutes=1)
                end_time = datetime.utcnow() + timedelta(minutes=1)

            delete_attempts_query = text("""
                DELETE FROM attempts 
                WHERE user_id = :user_id
                  AND question_id IN :qids
                  AND created_at BETWEEN :start_time AND :end_time
            """)
            db.execute(delete_attempts_query, {
                "user_id": user_id,
                "qids": tuple(set(qids)),
                "start_time": start_time,
                "end_time": end_time,
            })

        # 3. Delete the master record of the practice history
        delete_history_query = text("DELETE FROM practice_history WHERE id = :history_id")
        db.execute(delete_history_query, {"history_id": history_id})
        
        db.commit()

        return {"ok": True}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print(f"Error deleting practice history: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete practice history: {str(e)}")









