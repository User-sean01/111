from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..models.user import User

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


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


def _ensure_user_mastery_seed(db: Session, user_id: int) -> None:
    # If the user has no mastery record, initialize all concepts of this grade by their grade_level as assessing/mastery=0
    cnt = db.execute(text("SELECT COUNT(1) AS c FROM user_concept_mastery WHERE user_id=:uid"), {"uid": user_id}).scalar()
    if cnt and int(cnt) > 0:
        return
    grade = db.query(User).get(user_id).grade_level
    if not grade:
        return
    db.execute(
        text(
            """
            INSERT INTO user_concept_mastery(user_id, concept_id, mastery, confidence, status, last_practiced_at)
            SELECT :uid, c.id, 0.0, NULL, 'assessing', NULL
            FROM concepts c
            JOIN modules m ON m.id=c.module_id
            WHERE m.year_level=:grade
              AND NOT EXISTS (
                SELECT 1 FROM user_concept_mastery u
                WHERE u.user_id=:uid AND u.concept_id=c.id
              )
            """
        ),
        {"uid": user_id, "grade": grade},
    )
    db.commit()


@router.get("/curricula")
def list_curricula(authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    # Auto-initialize mastery
    _ensure_user_mastery_seed(db, sess.user_id)
    sql = text(
        """
        SELECT DISTINCT m.curriculum_code
        FROM user_concept_mastery u
        JOIN concepts c ON c.id=u.concept_id
        JOIN modules  m ON m.id=c.module_id
        WHERE u.user_id=:uid
        ORDER BY m.curriculum_code
        """
    )
    rows = db.execute(sql, {"uid": sess.user_id}).mappings().all()
    return {"ok": True, "items": [r["curriculum_code"] for r in rows]}


@router.get("/modules")
def list_modules(curriculum: str, year: int, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    # Module Mastery: Weighted completion degree based on the difficulty of all questions under the module (1/2/3/4 -> Weight 1/2/3/4)
    sql = text(
        """
        SELECT m.id,
               m.module_name,
               CASE WHEN denom.total_w > 0
                    THEN COALESCE(done.done_w, 0) / denom.total_w
                    ELSE 0 END AS mastery
        FROM modules m
        LEFT JOIN (
          SELECT c.module_id,
                 SUM(CASE q.difficulty
                       WHEN 1 THEN 1
                       WHEN 2 THEN 2
                       WHEN 3 THEN 3
                       WHEN 4 THEN 4
                       ELSE 0 END) AS total_w
          FROM questions q
          JOIN concepts c ON c.id = q.concept_id
          GROUP BY c.module_id
        ) denom ON denom.module_id = m.id
        LEFT JOIN (
          SELECT c.module_id,
                 SUM(CASE q.difficulty
                       WHEN 1 THEN 1
                       WHEN 2 THEN 2
                       WHEN 3 THEN 3
                       WHEN 4 THEN 4
                       ELSE 0 END) AS done_w
          FROM (SELECT DISTINCT a.question_id
                FROM attempts a
                WHERE a.user_id = :uid AND a.correct = 1) d
          JOIN questions q ON q.id = d.question_id
          JOIN concepts c ON c.id = q.concept_id
          GROUP BY c.module_id
        ) done ON done.module_id = m.id
        WHERE m.curriculum_code=:cur AND m.year_level=:yr
        ORDER BY m.module_name
        """
    )
    rows = db.execute(sql, {"uid": sess.user_id, "cur": curriculum, "yr": year}).mappings().all()
    return {"ok": True, "items": [{"module_id": r["id"], "module_name": r["module_name"], "mastery": float(r["mastery"]) if r["mastery"] is not None else 0.0} for r in rows]}


@router.get("/year_mastery")
def year_mastery(curriculum: str, year: int, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    # Grade overall mastery: The difficulty weighted completion degree of all questions in this grade (and system)
    sql = text(
        """
        SELECT CASE WHEN denom.total_w > 0
                    THEN COALESCE(done.done_w, 0) / denom.total_w
                    ELSE 0 END AS mastery
        FROM (
          SELECT SUM(CASE q.difficulty
                      WHEN 1 THEN 1
                      WHEN 2 THEN 2
                      WHEN 3 THEN 3
                      WHEN 4 THEN 4
                      ELSE 0 END) AS total_w
          FROM questions q
          JOIN concepts c ON c.id = q.concept_id
          JOIN modules m ON m.id = c.module_id
          WHERE m.curriculum_code=:cur AND m.year_level=:yr
        ) denom
        LEFT JOIN (
          SELECT SUM(CASE q.difficulty
                      WHEN 1 THEN 1
                      WHEN 2 THEN 2
                      WHEN 3 THEN 3
                      WHEN 4 THEN 4
                      ELSE 0 END) AS done_w
          FROM (SELECT DISTINCT a.question_id
                FROM attempts a
                WHERE a.user_id = :uid AND a.correct = 1) d
          JOIN questions q ON q.id = d.question_id
          JOIN concepts c ON c.id = q.concept_id
          JOIN modules m ON m.id = c.module_id
          WHERE m.curriculum_code=:cur AND m.year_level=:yr
        ) done ON 1=1
        """
    )
    row = db.execute(sql, {"uid": sess.user_id, "cur": curriculum, "yr": year}).mappings().first()
    mastery = float(row["mastery"]) if row and row["mastery"] is not None else 0.0
    return {"ok": True, "mastery": mastery}


@router.get("/concepts")
def list_concepts(module_id: int, authorization: str | None = Header(default=None), token: str | None = None, db: Session = Depends(get_db)):
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    # Display all concepts under this module, left link the user's mastery level, no record, default 0
    sql = text(
        """
        SELECT c.id,
               c.concept_code,
               c.topic,
               c.learning_objective,
               COALESCE(u.mastery, 0) AS mastery,
               COALESCE(u.status, 'assessing') AS status
        FROM concepts c
        LEFT JOIN user_concept_mastery u
          ON u.concept_id = c.id AND u.user_id = :uid
        WHERE c.module_id = :mid
        ORDER BY c.concept_code
        """
    )
    rows = db.execute(sql, {"uid": sess.user_id, "mid": module_id}).mappings().all()
    items = []
    for r in rows:
        items.append({
            "concept_id": r["id"],
            "concept_code": r["concept_code"],
            "topic": r["topic"],
            "learning_objective": r.get("learning_objective"),
            "mastery": float(r["mastery"]) if r["mastery"] is not None else 0.0,
            "status": r["status"],
        })
    return {"ok": True, "items": items}
@router.get("/logins")
def login_dates(
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db)
):
    jwt = _jwt(authorization, token)
    
    # Find the user corresponding to the token
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")
    
    sql = text("""
        SELECT DATE(created_at) AS d
        FROM sessions
        WHERE user_id = :uid
        GROUP BY DATE(created_at)
        ORDER BY d DESC
    """)

    rows = db.execute(sql, {"uid": sess.user_id}).mappings().all()

    return {
        "ok": True,
        "dates": [r["d"].isoformat() for r in rows]
    }


