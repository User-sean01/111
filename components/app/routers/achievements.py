from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text

from ..core.db import SessionLocal
from ..models.session import Session as UserSession
from ..models.user import User
from ..models.practice_history import PracticeHistory
from ..models.chat import ChatHistory


router = APIRouter(prefix="/achievements", tags=["achievements"])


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


def _get_login_dates(db: Session, user_id: int) -> List[str]:
    sql = text(
        """
        SELECT DATE(created_at) AS d
        FROM sessions
        WHERE user_id = :uid
        GROUP BY DATE(created_at)
        ORDER BY d ASC
        """
    )
    rows = db.execute(sql, {"uid": user_id}).mappings().all()
    return [r["d"].isoformat() for r in rows]


def _get_first_login_at(db: Session, user_id: int) -> Optional[datetime]:
    row = db.execute(
        text("SELECT MIN(created_at) AS first_at FROM sessions WHERE user_id=:uid"),
        {"uid": user_id},
    ).mappings().first()
    return row["first_at"] if row and row.get("first_at") else None


def _daily_driver_achieved_detail(login_dates: List[str]) -> tuple[bool, Optional[datetime]]:
    """
    Swipe the 7-day window among all login dates. As long as there are at least 5 logins within any window, the goal is achieved.
    Return (whether achieved, the date of achievement - take the last day of the window that meets the condition).
    """
    if not login_dates:
        return False, None
    from datetime import date, timedelta, datetime as _dt

    # If the input has been in ascending ORDER (_get_login_dates using ORDER BY ASC), perform a duplicate removal again
    unique_days = []
    seen = set()
    for s in login_dates:
        if s in seen:
            continue
        seen.add(s)
        unique_days.append(s)

    ds = [date.fromisoformat(s) for s in unique_days]
    i = 0
    for j in range(len(ds)):
        # Maintain the window span of [i, j] ≤ 6 days (i.e., within 7 days)
        while i <= j and (ds[j] - ds[i]).days > 6:
            i += 1
        if (j - i + 1) >= 5:
            # Take the last day within the window as the completion time
            achieved_at = _dt(ds[j].year, ds[j].month, ds[j].day)
            return True, achieved_at
    return False, None


def _bounce_back_achieved(login_dates: List[str]) -> bool:
    # The interval between two consecutive login days is >= 7 days, and there is a regression (i.e., there will be logins later)
    if not login_dates or len(login_dates) < 2:
        return False
    from datetime import date

    ds = [date.fromisoformat(d) for d in login_dates]
    for i in range(1, len(ds)):
        gap = (ds[i] - ds[i-1]).days
        if gap >= 7:
            return True
    return False


def _count_me_in_achieved(login_dates: List[str]) -> bool:
    # Achieved on the first login (as long as any login date exists)
    return len(login_dates) > 0


def _module_mastery_levels(db: Session, user_id: int) -> Dict[str, Any]:
    # Reuse the module mastery idea of dashboard, remove the grade/course restrictions, calculate the mastery of all modules, and take the maximum value for classification
    sql = text(
        """
        SELECT m.id,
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
        """
    )
    rows = db.execute(sql, {"uid": user_id}).mappings().all()
    max_mastery = 0.0
    for r in rows:
        try:
            v = float(r["mastery"]) if r["mastery"] is not None else 0.0
            if v > max_mastery:
                max_mastery = v
        except Exception:
            pass
    # Classification: 1% / 50% / 100%
    achieved = max_mastery >= 1.0 - 1e-9
    current_level = 100 if achieved else (50 if max_mastery >= 0.5 else (1 if max_mastery >= 0.01 else 0))
    return {"achieved": achieved, "current_level": current_level, "max": max_mastery}


def _concept_mastery_levels(db: Session, user_id: int) -> Dict[str, Any]:
    # Take the maximum mastery directly based on the user_concept_mastery table
    sql = text(
        """
        SELECT MAX(COALESCE(mastery, 0)) AS mx
        FROM user_concept_mastery
        WHERE user_id = :uid
        """
    )
    row = db.execute(sql, {"uid": user_id}).mappings().first()
    mx = float(row["mx"]) if row and row["mx"] is not None else 0.0
    achieved = mx >= 1.0 - 1e-9
    current_level = 100 if achieved else (50 if mx >= 0.5 else (1 if mx >= 0.01 else 0))
    return {"achieved": achieved, "current_level": current_level, "max": mx}


def _object_mastery_levels(db: Session, user_id: int) -> Dict[str, Any]:
    # Summarize with questions.learning_objective as the "learning object", calculate the completion degree of each object, and take the maximum value
    sql = text(
        """
        WITH denom AS (
          SELECT q.learning_objective AS obj,
                 SUM(CASE q.difficulty
                       WHEN 1 THEN 1
                       WHEN 2 THEN 2
                       WHEN 3 THEN 3
                       WHEN 4 THEN 4
                       ELSE 0 END) AS total_w
          FROM questions q
          WHERE q.learning_objective IS NOT NULL AND q.learning_objective <> ''
          GROUP BY q.learning_objective
        ),
        done AS (
          SELECT q.learning_objective AS obj,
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
          WHERE q.learning_objective IS NOT NULL AND q.learning_objective <> ''
          GROUP BY q.learning_objective
        )
        SELECT CASE WHEN denom.total_w > 0 THEN COALESCE(done.done_w, 0) / denom.total_w ELSE 0 END AS mastery
        FROM denom
        LEFT JOIN done ON done.obj = denom.obj
        """
    )
    rows = db.execute(sql, {"uid": user_id}).mappings().all()
    mx = 0.0
    for r in rows:
        try:
            v = float(r["mastery"]) if r["mastery"] is not None else 0.0
            if v > mx:
                mx = v
        except Exception:
            pass
    achieved = mx >= 1.0 - 1e-9
    current_level = 100 if achieved else (50 if mx >= 0.5 else (1 if mx >= 0.01 else 0))
    return {"achieved": achieved, "current_level": current_level, "max": mx}


def _outlier_achieved(db: Session, user_id: int) -> bool:
    # Option 1: In practice_history, there exists a situation where year > user grade
    user = db.query(User).get(user_id)
    try:
        user_grade = int(user.grade_level) if user and user.grade_level is not None else None
    except Exception:
        user_grade = None
    has_higher_practice = False
    if user_grade is not None:
        q = (
            db.query(PracticeHistory)
            .filter(PracticeHistory.user_id == user_id)
            .filter(PracticeHistory.year != None)
            .all()
        )
        for r in q:
            try:
                if r.year is not None and int(r.year) > user_grade:
                    has_higher_practice = True
                    break
            except Exception:
                continue
    if has_higher_practice:
        return True

    # Solution 2: In the attempts table, the module grade to which the question belongs is higher than the user grade
    if user_grade is not None:
        sql = text(
            """
            SELECT 1
            FROM attempts a
            JOIN questions q ON q.id = a.question_id
            JOIN concepts c ON c.id = q.concept_id
            JOIN modules  m ON m.id = c.module_id
            WHERE a.user_id=:uid AND a.correct IN (0,1)
              AND m.year_level > :grade
            LIMIT 1
            """
        )
        row = db.execute(sql, {"uid": user_id, "grade": user_grade}).first()
        if row:
            return True
    return False


def _worksheet_achievements(db: Session, user_id: int) -> Dict[str, bool]:
    # Determine based on the score_percentage of practice_history
    sql = text(
        """
        SELECT MAX(CASE WHEN score_percentage >= 100 THEN 1 ELSE 0 END) AS any_100,
               MAX(CASE WHEN score_percentage = 50  THEN 1 ELSE 0 END) AS any_50,
               MAX(CASE WHEN score_percentage >  50 AND score_percentage < 100 THEN 1 ELSE 0 END) AS any_gt50_not100,
               MAX(CASE WHEN score_percentage = 0   THEN 1 ELSE 0 END) AS any_0
        FROM practice_history
        WHERE user_id = :uid
        """
    )
    row = db.execute(sql, {"uid": user_id}).mappings().first()
    any_100 = bool(row and row.get("any_100"))
    any_50 = bool(row and row.get("any_50"))
    any_gt50_not100 = bool(row and row.get("any_gt50_not100"))
    any_0 = bool(row and row.get("any_0"))
    return {
        "decimal_point_perfect": any_100,
        "not_obtuse_anymore": any_50,
        "almost_there": any_gt50_not100,
        "factor_zero": any_0,
    }


def _ask_the_algebro_levels(db: Session, user_id: int) -> Dict[str, Any]:
    # Count the number of AI responses based on chat_history.messages_json
    total_ai = 0
    histories = db.query(ChatHistory).filter(ChatHistory.user_id == user_id).all()
    for h in histories:
        try:
            msgs = list(h.messages_json or [])
            for m in msgs:
                role = m.get("role") if isinstance(m, dict) else None
                if role == "ai":
                    total_ai += 1
        except Exception:
            continue
    achieved = total_ai >= 20
    current_level = 20 if achieved else (1 if total_ai >= 1 else 0)
    return {"achieved": achieved, "current_level": current_level, "count": total_ai}


def _load_user_achievements_map(db: Session, user_id: int) -> Dict[str, Dict[str, Any]]:
    """return {achievement_id: {achieved_at, current_level}}"""
    try:
        rows = db.execute(
            text(
                """
                SELECT achievement_id, achieved_at, current_level
                FROM user_achievements
                WHERE user_id=:uid
                """
            ),
            {"uid": user_id},
        ).mappings().all()
    except Exception:
        return {}
    m: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        m[str(r["achievement_id"])]= {"achieved_at": r.get("achieved_at"), "current_level": r.get("current_level")}
    return m


def _upsert_user_achievement(
    db: Session,
    user_id: int,
    achievement_id: str,
    achieved: bool,
    current_level: Optional[int] = None,
    achieved_at_hint: Optional[datetime] = None,
) -> Optional[datetime]:
    """
    Make sure there is a record in user_achievements; Write achieved_at when achieved for the first time; Synchronize current_level.
    If the table does not exist, silently return None (only for non-blocking queries).
    """
    try:
        # Read the existing rows
        row = db.execute(
            text(
                """
                SELECT id, achieved_at, current_level
                FROM user_achievements
                WHERE user_id=:uid AND achievement_id=:aid
                LIMIT 1
                """
            ),
            {"uid": user_id, "aid": achievement_id},
        ).mappings().first()

        now_dt = datetime.utcnow()
        if not row:
            # Insert
            achieved_at_value = achieved_at_hint if achieved else None
            db.execute(
                text(
                    """
                    INSERT INTO user_achievements(user_id, achievement_id, achieved_at, current_level, created_at, updated_at)
                    VALUES(:uid, :aid, :achieved_at, :lvl, :now, :now)
                    """
                ),
                {
                    "uid": user_id,
                    "aid": achievement_id,
                    "achieved_at": achieved_at_value,
                    "lvl": current_level if current_level is not None else 0,
                    "now": now_dt,
                },
            )
            db.commit()
            return achieved_at_value
        else:
            existing_achieved_at = row.get("achieved_at")
            existing_level = row.get("current_level")
            new_achieved_at = existing_achieved_at
            set_achieved_at = False
            if achieved and not existing_achieved_at:
                new_achieved_at = achieved_at_hint or now_dt
                set_achieved_at = True
            level_to_set = existing_level
            if current_level is not None and current_level != existing_level:
                level_to_set = current_level
            if set_achieved_at or (current_level is not None and current_level != existing_level):
                db.execute(
                    text(
                        """
                        UPDATE user_achievements
                        SET achieved_at=:achieved_at, current_level=:lvl, updated_at=:now
                        WHERE user_id=:uid AND achievement_id=:aid
                        """
                    ),
                    {
                        "achieved_at": new_achieved_at,
                        "lvl": level_to_set if level_to_set is not None else existing_level,
                        "now": now_dt,
                        "uid": user_id,
                        "aid": achievement_id,
                    },
                )
                db.commit()
            return new_achieved_at
    except Exception:
        # The table may not have been created. Do not interrupt the process
        return None


@router.get("")
def get_achievements(
    authorization: str | None = Header(default=None),
    token: str | None = None,
    db: Session = Depends(get_db),
):
    """
    Return the current achievement attainment status of the user (real-time calculation, not persistent).
    - Done and Dust-ed: The mastery of any module is 100%, and the milestones are 1% and 50%
    - Level Cleared: The mastery of any concept is 100%, and the milestones are 1% and 50%
    - Zero to Hero: The mastery rate of any learning object is 100%, and the milestones are 1% and 50%
    - The Outlier: Challenge senior grade exercises/questions
    - Daily Driver: Log in for at least 5 days within 7 days
    - The Bounce Back: Return after an interval of ≥ 7 days between adjacent login days
    - Count me in: First login (as long as there is one login)
    - Decimal Point Perfect: The accuracy rate of any worksheet is 100%
    - Not Obtuse Anymore: The accuracy rate of any worksheet is 50%
    - Almost There: The accuracy rate of any worksheet is greater than 50% and less than 100%
    - Factor Zero: The accuracy rate of any worksheet is 0%
    - Ask the Algebro: The number of conversations with AI ≥ 20, milestone: 1
    - Master of the Universe: Unlock all the above achievements
    """
    jwt = _jwt(authorization, token)
    sess = db.query(UserSession).filter(UserSession.token == jwt).first()
    if not sess:
        raise HTTPException(status_code=401, detail="unauthorized")

    user_id = sess.user_id

    # Login-Related
    login_dates = _get_login_dates(db, user_id)
    daily_driver_ok, daily_driver_at = _daily_driver_achieved_detail(login_dates)
    bounce_back = _bounce_back_achieved(login_dates)
    count_me_in = _count_me_in_achieved(login_dates)

    # Mastery related
    mod = _module_mastery_levels(db, user_id)
    con = _concept_mastery_levels(db, user_id)
    obj = _object_mastery_levels(db, user_id)

    # Related to practice scores
    wks = _worksheet_achievements(db, user_id)

    # Leapfrog challenge
    outlier = _outlier_achieved(db, user_id)

    # Related to AI dialogue
    chat = _ask_the_algebro_levels(db, user_id)

    items: List[Dict[str, Any]] = []

    # Progression achievements with milestones
    items.append({
        "id": "done_and_dusted",
        "name": "Done and Dust-ed",
        "description": "Complete modules - Next milestone: 50% completion, Ultimate goal: 100% completion",
        "type": "normal",
        "category": "Module",
        "baseId": "done_and_dusted",
        "achieved": bool(mod["achieved"]),
        "currentLevel": int(mod["current_level"]),
    })
    items.append({
        "id": "level_cleared",
        "name": "Level Cleared",
        "description": "Complete topics - Next milestone: 50% completion, Ultimate goal: 100% completion",
        "type": "normal",
        "category": "Topic",
        "baseId": "level_cleared",
        "achieved": bool(con["achieved"]),
        "currentLevel": int(con["current_level"]),
    })
    items.append({
        "id": "zero_to_hero",
        "name": "Zero to Hero",
        "description": "Complete objects - Next milestone: 50% completion, Ultimate goal: 100% completion",
        "type": "normal",
        "category": "Object",
        "baseId": "zero_to_hero",
        "achieved": bool(obj["achieved"]),
        "currentLevel": int(obj["current_level"]),
    })

    # Hidden / special
    items.append({
        "id": "the_outlier",
        "name": "The Outlier",
        "description": "Challenge worksheet not for your year level (Hidden Achievement)",
        "type": "hidden",
        "category": "Special",
        "achieved": bool(outlier),
    })
    items.append({
        "id": "the_bounce_back",
        "name": "The Bounce Back",
        "description": "Return to learning after days away (Hidden Achievement)",
        "type": "hidden",
        "category": "Special",
        "achieved": bool(bounce_back),
    })
    items.append({
        "id": "almost_there",
        "name": "Almost There",
        "description": "Good progress - Achieve >50% accuracy in practice (Hidden Achievement)",
        "type": "hidden",
        "category": "Special",
        "achieved": bool(wks["almost_there"]),
    })
    items.append({
        "id": "factor_zero",
        "name": "Factor Zero",
        "description": "Just getting started - Begin practicing with 0% accuracy (Hidden Achievement)",
        "type": "hidden",
        "category": "Special",
        "achieved": bool(wks["factor_zero"]),
    })

    # Singles (normal)
    items.append({
        "id": "daily_driver",
        "name": "Daily Driver",
        "description": "Login 5 days within 7 days",
        "type": "normal",
        "category": "Consistency",
        "achieved": bool(daily_driver_ok),
    })
    items.append({
        "id": "count_me_in",
        "name": "Count me in",
        "description": "Complete your first login",
        "type": "normal",
        "category": "Getting Started",
        "achieved": bool(count_me_in),
    })
    items.append({
        "id": "decimal_point_perfect",
        "name": "Decimal Point Perfect",
        "description": "Perfect mastery - Achieve 100% accuracy in practice",
        "type": "normal",
        "category": "Practice",
        "achieved": bool(wks["decimal_point_perfect"]),
    })
    items.append({
        "id": "not_obtuse_anymore",
        "name": "Not Obtuse Anymore",
        "description": "Good progress - Achieve high accuracy in practice",
        "type": "normal",
        "category": "Practice",
        "achieved": bool(wks["not_obtuse_anymore"]),
    })

    # AI Chat (progression)
    items.append({
        "id": "ask_the_algebro",
        "name": "Ask the Algebro",
        "description": "Have conversations with AI - Next milestone: 20 conversations",
        "type": "normal",
        "category": "AI Chat",
        "baseId": "ask_the_algebro",
        "achieved": bool(chat["achieved"]),
        "currentLevel": int(chat["current_level"]),
    })

    # Ultimate - all complete (including Hidden achievements)
    others_achieved = all(it.get("achieved", False) for it in items)
    items.append({
        "id": "master_of_the_universe",
        "name": "Master of the Universe",
        "description": "Complete all achievements (including normal and hidden)",
        "type": "normal",
        "category": "Ultimate",
        "achieved": bool(others_achieved),
    })

    # Persist achieved_at/current_level and backfill achievedDate
    first_login_at = _get_first_login_at(db, user_id)
    records = _load_user_achievements_map(db, user_id)
    results: List[Dict[str, Any]] = []
    for it in items:
        aid = it.get("id")
        if not aid:
            continue
        achieved = bool(it.get("achieved"))
        current_level = it.get("currentLevel") if it.get("currentLevel") is not None else None
        hint = None
        if aid == "count_me_in" and achieved and first_login_at is not None:
            hint = first_login_at
        elif aid == "daily_driver" and achieved and daily_driver_at is not None:
            hint = daily_driver_at
        achieved_at = _upsert_user_achievement(db, user_id, str(aid), achieved, current_level, hint)
        # Read back the existing achieved_at (if _upsert is not executed, use the old record)
        if achieved_at is None and records.get(str(aid), {}).get("achieved_at"):
            achieved_at = records[str(aid)]["achieved_at"]
        item_out = dict(it)
        if achieved_at:
            try:
                item_out["achievedDate"] = achieved_at.isoformat()
            except Exception:
                item_out["achievedDate"] = str(achieved_at)
        results.append(item_out)

    return {"ok": True, "items": results}


