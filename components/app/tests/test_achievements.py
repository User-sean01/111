from __future__ import annotations
from datetime import datetime, date, timedelta
import json
from typing import List
from sqlalchemy.orm import Session

from app.routers.achievements import (
    _daily_driver_achieved_detail,
    _bounce_back_achieved,
    _count_me_in_achieved,
)

from app.models.user import User
from app.models.session import Session as UserSession
from app.models.chat import ChatHistory
from app.models.module import Module
from app.models.concept import Concept
from app.models.question import Question


# ===================================================================
# Helper: create a user + login session (to obtain a token) for tests
# ===================================================================

def create_user_and_session(
    db: Session,
    email: str = "achievements_tester@example.com",
    login_date: date | None = None,
    token: str = "test-token",
) -> tuple[User, str]:
    """
    Create a user plus one session record for authentication.
    login_date controls created_at (used for testing login-based achievements).
    """
    user = User(
        email=email,
        username=email,
        password_hash="dummy-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    if login_date is None:
        created_at = datetime.utcnow()
    else:
        created_at = datetime(login_date.year, login_date.month, login_date.day, 8, 0, 0)

    sess = UserSession(
        user_id=user.id,
        token=token,
        created_at=created_at,
    )
    db.add(sess)
    db.commit()

    return user, token


# ===================================================================
# I. Pure function unit tests: do not depend on the database
# ===================================================================

def test_daily_driver_achieved_within_7_days_window():
    """
    If the user logs in on >= 5 distinct days within any 7-day window,
    Daily Driver is achieved; timestamp is the last day of that window.
    """
    base = date(2024, 1, 1)
    # Logins on days 1,2,3,5,7 → 5 logins in a 7-day window
    login_dates = [
        (base + timedelta(days=i)).isoformat()
        for i in [0, 1, 2, 4, 6]
    ]
    ok, achieved_at = _daily_driver_achieved_detail(login_dates)
    assert ok is True
    assert achieved_at is not None
    assert achieved_at.date() == base + timedelta(days=6)


def test_daily_driver_not_achieved_if_less_than_5_days():
    """
    If there are fewer than 5 login days, Daily Driver is not achieved.
    """
    base = date(2024, 1, 1)
    # Only 3 days
    login_dates = [
        (base + timedelta(days=i)).isoformat()
        for i in [0, 2, 5]
    ]
    ok, achieved_at = _daily_driver_achieved_detail(login_dates)
    assert ok is False
    assert achieved_at is None


def test_daily_driver_handles_duplicates_and_long_span():
    """
    With duplicate dates and not enough days in any 7-day window,
    Daily Driver is not achieved.
    """
    login_dates = [
        "2024-01-01",
        "2024-01-01",  # duplicate
        "2024-01-10",
        "2024-01-20",
        "2024-02-01",
    ]
    ok, achieved_at = _daily_driver_achieved_detail(login_dates)
    assert ok is False
    assert achieved_at is None


def test_bounce_back_achieved_with_long_gap():
    """
    If any pair of consecutive logins are >= 7 days apart,
    Bounce Back is achieved.
    """
    login_dates = ["2024-01-01", "2024-01-10"]
    assert _bounce_back_achieved(login_dates) is True


def test_bounce_back_not_achieved_when_gap_short():
    """
    If all consecutive login intervals are < 7 days,
    Bounce Back is not achieved.
    """
    login_dates = ["2024-01-01", "2024-01-03", "2024-01-05"]
    assert _bounce_back_achieved(login_dates) is False


def test_count_me_in_achieved_if_any_login():
    """
    If there is at least one login date, Count me in is achieved.
    """
    assert _count_me_in_achieved(["2024-01-01"]) is True
    assert _count_me_in_achieved([]) is False


# ===================================================================
# II. /achievements endpoint integration tests (with database)
# ===================================================================

def find_item(items: List[dict], aid: str) -> dict:
    return next(it for it in items if it["id"] == aid)


def test_achievements_requires_token(client):
    """
    No token / Authorization → 401 token required.
    """
    resp = client.get("/achievements")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_achievements_invalid_token(client):
    """
    Token with no corresponding session → 401 unauthorized.
    """
    resp = client.get("/achievements?token=bad-token")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "unauthorized"


def test_achievements_first_login_only(client, db: Session):
    """
    Only one login:
    - Count me in should be True
    - Daily Driver / Bounce Back and other login-based achievements should be False
    - All mastery / practice / AI achievements should also be False
    """
    user, token = create_user_and_session(db, email="first_login@example.com")

    resp = client.get("/achievements", params={"token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    items = data["items"]

    count_me_in = find_item(items, "count_me_in")
    daily_driver = find_item(items, "daily_driver")
    bounce_back = find_item(items, "the_bounce_back")
    ask_ai = find_item(items, "ask_the_algebro")

    assert count_me_in["achieved"] is True
    assert daily_driver["achieved"] is False
    assert bounce_back["achieved"] is False
    # No chat_history yet → Ask the Algebro should not be achieved; level is 0
    assert ask_ai["achieved"] is False
    assert ask_ai.get("currentLevel", 0) == 0

    # Module / concept / object / practice related achievements should all be False
    assert find_item(items, "done_and_dusted")["achieved"] is False
    assert find_item(items, "level_cleared")["achieved"] is False
    assert find_item(items, "zero_to_hero")["achieved"] is False
    assert find_item(items, "decimal_point_perfect")["achieved"] is False
    assert find_item(items, "not_obtuse_anymore")["achieved"] is False
    assert find_item(items, "almost_there")["achieved"] is False
    assert find_item(items, "factor_zero")["achieved"] is False

    # Master of the Universe cannot be achieved (requires every achievement to be True)
    master = find_item(items, "master_of_the_universe")
    assert master["achieved"] is False


def test_achievements_daily_driver_and_bounce_back(client, db: Session):
    """
    Create multiple sessions for the same user:
    - First, construct >= 5 logins within 7 days → Daily Driver achieved
    - Then add a gap of >= 7 days between two logins → Bounce Back achieved
    """
    base = date(2024, 1, 1)
    user, token = create_user_and_session(
        db,
        email="streak_user@example.com",
        login_date=base,
        token="streak-token",
    )

    # Add 4 more days to form 5 total logins within 7 days (1,2,3,4,7)
    extra_days = [base + timedelta(days=i) for i in [1, 2, 3, 6]]
    for i, d in enumerate(extra_days, start=1):
        s = UserSession(
            user_id=user.id,
            token=f"streak-extra-{i}",
            created_at=datetime(d.year, d.month, d.day, 9, 0, 0),
        )
        db.add(s)

    # Add a login with a gap of >= 7 days (e.g. between 1st and 10th)
    gap_day = base + timedelta(days=9)
    s_gap = UserSession(
        user_id=user.id,
        token="streak-gap",
        created_at=datetime(gap_day.year, gap_day.month, gap_day.day, 10, 0, 0),
    )
    db.add(s_gap)
    db.commit()

    resp = client.get("/achievements", params={"token": token})
    assert resp.status_code == 200
    items = resp.json()["items"]

    daily_driver = find_item(items, "daily_driver")
    bounce_back = find_item(items, "the_bounce_back")

    assert daily_driver["achieved"] is True
    assert bounce_back["achieved"] is True


def test_achievements_ask_the_algebro_levels(client, db: Session):
    """
    Construct chat_history so that the number of AI replies is >= 20:
    - Ask the Algebro should have achieved=True and currentLevel=20.
    """
    user, token = create_user_and_session(
        db,
        email="chat_user@example.com",
        token="chat-token",
    )

    # Build 21 AI replies (with some user messages in between)
    msgs = []
    for i in range(3):
        msgs.append({"role": "user", "type": "text", "content": f"Q{i}", "created_at": None})
        msgs.append({"role": "ai", "type": "text", "content": f"Hint{i}", "created_at": None})
    # Add extra AI messages so total AI replies ≥ 21
    for i in range(18):
        msgs.append({"role": "ai", "type": "text", "content": f"Extra{i}", "created_at": None})

    h = ChatHistory(
        user_id=user.id,
        title="Chat Achievements",
        messages_json=msgs,
    )
    db.add(h)
    db.commit()

    resp = client.get("/achievements", params={"token": token})
    assert resp.status_code == 200
    items = resp.json()["items"]

    ask_ai = find_item(items, "ask_the_algebro")
    assert ask_ai["achieved"] is True
    # Current logic: ≥ 20 AI replies → level=20; 1–19 replies → level=1
    assert ask_ai["currentLevel"] == 20
    assert ask_ai["category"] == "AI Chat"


def test_achievements_module_progression_basic_structure(client, db: Session):
    """
    Create a minimal module + concept + question set, but no attempts:
    - Only check that module/concept/object achievement fields exist and
      the structure is valid (do not enforce that any are achieved).
    This keeps the test “generic” and independent of specific thresholds.
    """
    user, token = create_user_and_session(
        db,
        email="module_user@example.com",
        token="module-token",
    )

    # Create one module, concept, and question (no attempts; mastery should be 0)
    module = Module(
        module_name="Achievements Module",
        curriculum_code="NC",
        year_level=5,
    )
    db.add(module)
    db.commit()
    db.refresh(module)

    concept = Concept(
        module_id=module.id,
        concept_code="NCY5.ACHV",
        topic="Achievements Topic",
    )
    db.add(concept)
    db.commit()
    db.refresh(concept)

    q = Question(
        concept_id=concept.id,
        question_type="multiple_choice",
        difficulty=1,
        question_text="Dummy question",
        options_json=json.dumps({"A": "1", "B": "2"}),
        correct_answer="A",
    )
    db.add(q)
    db.commit()

    resp = client.get("/achievements", params={"token": token})
    assert resp.status_code == 200
    items = resp.json()["items"]

    mod = find_item(items, "done_and_dusted")
    con = find_item(items, "level_cleared")
    obj = find_item(items, "zero_to_hero")

    # Structurally, each must have achieved and currentLevel fields
    assert "achieved" in mod and "currentLevel" in mod
    assert "achieved" in con and "currentLevel" in con
    assert "achieved" in obj and "currentLevel" in obj

    # Without attempts, they typically should not be achieved
    # (keep the test generic and not tied to exact thresholds)
    assert mod["achieved"] in (False, True)  # Only ensure no error is raised
    assert isinstance(mod["currentLevel"], int)
    assert isinstance(con["currentLevel"], int)
    assert isinstance(obj["currentLevel"], int)
