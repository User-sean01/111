from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from typing import Any
from sqlalchemy.orm import Session
from sqlalchemy import text
import json

from ..core.db import SessionLocal
from ..models.session import Session as UserSession


router = APIRouter(prefix="/attempts", tags=["attempts"])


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


class AttemptIn(BaseModel):
    question_id: int
    # Tolerate objects {type, content} or strings passed from the front end
    answer: Any

def _to_answer_text(v: Any) -> str:
    if isinstance(v, str):
        return v
    try:
        # Common Forms: {type: 'text'/'file', content: string}
        if isinstance(v, dict) and "content" in v:
            c = v.get("content")
            if isinstance(c, (str, int, float)):
                return str(c)
        # Others: Convert to JSON string (as a fallback)
        return json.dumps(v, ensure_ascii=False)
    except Exception:
        return str(v)




def _count_total_attempts_for_concept(db: Session, user_id: int, concept_id: int) -> int:
    # practice attempts
    row1 = db.execute(text(
        """
        SELECT COUNT(*) AS c
        FROM attempts a
        JOIN questions q ON q.id = a.question_id
        WHERE a.user_id=:uid AND q.concept_id=:cid
        """
    ), {"uid": user_id, "cid": concept_id}).mappings().first()
    c1 = int(row1["c"]) if row1 and row1["c"] is not None else 0
    # chat attempts
    row2 = db.execute(text(
        """
        SELECT COUNT(*) AS c
        FROM chat_attempts ca
        WHERE ca.user_id=:uid AND ca.concept_id=:cid
        """
    ), {"uid": user_id, "cid": concept_id}).mappings().first()
    c2 = int(row2["c"]) if row2 and row2["c"] is not None else 0
    return c1 + c2


@router.post("")
def submit_attempt(payload: AttemptIn, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    # Scoring: Only objective questions are supported (mcq/true_false); All other types are uniformly treated as errors
    q = db.execute(text("SELECT concept_id, question_type, correct_answer, options_json FROM questions WHERE id=:qid"), {"qid": payload.question_id}).mappings().first()
    if not q:
        raise HTTPException(status_code=404, detail="question not found")

    # Obtain conceptual information
    c = db.execute(text("SELECT concept_code, topic FROM concepts WHERE id=:cid"), {"cid": q["concept_id"]}).mappings().first()
    
    # Obtain learning objectives
    lo = db.execute(text("SELECT learning_objective FROM questions WHERE id=:qid"), {"qid": payload.question_id}).mappings().first()

    qt = (q["question_type"] or '').lower().strip()
    correct_answer = q["correct_answer"] or ""

    score: float
    ua_text = _to_answer_text(payload.answer)
    if qt == "true_false":
        ua = (ua_text or "").strip().lower()
        ra = (q["correct_answer"] or "").strip().lower()
        correct = 1 if ua == ra else 0
        score = 1.0 if correct else 0.0
    elif qt == "mcq":
        correct = 1 if (ua_text.strip() == (q["correct_answer"] or "").strip()) else 0
        score = 1.0 if correct else 0.0
    else:
        # Non-supported types: Uniformly handle as errors to avoid front-end error reports
        correct = 0
        score = 0.0
    # Compatible with historical data tables: Some snapshots still contain time_ms, hint_used and NOT NULL
    try:
        db.execute(text(
            """
            INSERT INTO attempts(user_id, question_id, selected, correct, score)
            VALUES(:uid, :qid, :ans, :ok, :score)
            """
        ), {
            "uid": sess.user_id,
            "qid": payload.question_id,
            "ans": ua_text,
            "ok": correct,
            "score": score,
        })
    except Exception:
        try:
            db.execute(text(
                """
                INSERT INTO attempts(user_id, question_id, selected, correct, score, time_ms, hint_used)
                VALUES(:uid, :qid, :ans, :ok, :score, 0, 0)
                """
            ), {
                "uid": sess.user_id,
                "qid": payload.question_id,
                "ans": ua_text,
                "ok": correct,
                "score": score,
            })
        except Exception as e:
            # Return errors in JSON format to prevent front-end parsing failures

            db.rollback()
            return {"ok": False, "error": f"attempts insert failed: {str(e)}"}
    # Mastery degree = Completion degree (weighted) : Determined only by practice
    # Let the weight w(difficulty) = {1->1, 2->2, 3->3, 4->4};
    # mastery = sum_{different questions correctly answered by the user}(w)/sum_{all questions under the concept}(w)
    total_w_row = db.execute(text(
        """
        SELECT COALESCE(SUM(
            CASE difficulty
                WHEN 1 THEN 1
                WHEN 2 THEN 2
                WHEN 3 THEN 3
                WHEN 4 THEN 4
                ELSE 0
            END
        ), 0) AS total_w
        FROM questions
        WHERE concept_id=:cid
        """
    ), {"cid": q["concept_id"]}).mappings().first()
    total_w = float(total_w_row["total_w"]) if total_w_row and total_w_row["total_w"] is not None else 0.0

    if total_w > 0.0:
        done_w_row = db.execute(text(
            """
            SELECT COALESCE(SUM(weight_val), 0) AS done_w
            FROM (
                SELECT DISTINCT a.question_id,
                       CASE q.difficulty
                           WHEN 1 THEN 1
                           WHEN 2 THEN 2
                           WHEN 3 THEN 3
                           WHEN 4 THEN 4
                           ELSE 0
                       END AS weight_val
                FROM attempts a
                JOIN questions q ON q.id = a.question_id
                WHERE a.user_id=:uid AND q.concept_id=:cid AND a.correct=1
            ) t
            """
        ), {"uid": sess.user_id, "cid": q["concept_id"]}).mappings().first()
        done_w = float(done_w_row["done_w"]) if done_w_row and done_w_row["done_w"] is not None else 0.0
        mastery_value = max(0.0, min(1.0, done_w / total_w))
    else:
        mastery_value = 0.0

    db.execute(text(
        """
        INSERT INTO user_concept_mastery(user_id, concept_id, mastery, confidence, status, last_practiced_at)
        VALUES(:uid, :cid, :mval, NULL, 'practice', NOW())
        ON DUPLICATE KEY UPDATE
          mastery = VALUES(mastery),
          last_practiced_at = NOW(),
          status = 'practice'
        """
    ), {
        "uid": sess.user_id,
        "cid": q["concept_id"],
        "mval": mastery_value,
    })
    db.commit()
    # Return concepts, learning objectives, and question explanations for easy front-end presentation
    c = db.execute(text("SELECT concept_code, topic FROM concepts WHERE id=:cid"), {"cid": q["concept_id"]}).mappings().first()
    lo = db.execute(text("SELECT learning_objective FROM questions WHERE id=:qid"), {"qid": payload.question_id}).mappings().first()
    exp = db.execute(text("SELECT explanation FROM questions WHERE id=:qid"), {"qid": payload.question_id}).mappings().first()
    # Parse options_json and return it in the response
    options = None
    try:
        if q.get("options_json"):
            options = json.loads(q["options_json"])  # type: ignore[arg-type]
    except Exception:
        options = None
    if options is None and qt == "true_false":
        options = {"True": "True", "False": "False"}
    return {
        "ok": True,
        "correct": bool(correct),
        "score": score,
        "concept": {
            "concept_id": q["concept_id"],
            "concept_code": c["concept_code"] if c else None,
            "topic": c["topic"] if c else None,
            "learning_objective": lo["learning_objective"] if lo else None,
        },
        "explanation": exp["explanation"] if exp else None,
        "correct_answer": q["correct_answer"],
        "options": options,
    }


