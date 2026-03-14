from __future__ import annotations
import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.db import engine
from app.models.user import User
from app.models.session import Session as UserSession
from app.models.module import Module
from app.models.concept import Concept
from app.models.question import Question


# --------- Helper: create user & Session (token) ---------

def create_user_and_session(db: Session) -> tuple[User, str]:
    """
    Create a dedicated test user and one session, to call APIs via token.
    We do not go through /auth; this just simulates an “already logged-in” user.
    """
    email = f"e2e_{uuid4().hex}@example.com"
    user = User(
        email=email,
        username="e2e-user",
        password_hash="dummy-hash",  # password is not actually checked in tests
        age=11,
        grade_level=6,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = uuid4().hex
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()

    return user, token


def create_module_concept_question(
    db: Session,
    *,
    curriculum: str = "AC",
    year: int = 6,
) -> tuple[Module, Concept, Question]:
    """
    Create a module + concept + question, to be reused in attempts /
    practice_history / dashboard and related routes.
    """
    module = Module(
        curriculum_code=curriculum,
        year_level=year,
        module_name="E2E Module",
    )
    db.add(module)
    db.commit()
    db.refresh(module)

    concept = Concept(
        module_id=module.id,
        concept_code="E2E-CONCEPT",
        topic="E2E Topic",
        learning_objective="E2E Learning Objective",
    )
    db.add(concept)
    db.commit()
    db.refresh(concept)

    question = Question(
        concept_id=concept.id,
        question_type="mcq",
        difficulty=2,
        question_text="What is 1 + 1?",
        options_json=json.dumps({"A": "1", "B": "2"}),
        correct_answer="B",
        explanation="1 + 1 = 2",
    )
    db.add(question)
    db.commit()
    db.refresh(question)

    return module, concept, question


# ======================================================================
# Scenario 1: Answering a question → Dashboard year mastery + achievements
# ======================================================================

@pytest.mark.skipif(
    engine.dialect.name == "sqlite",
    reason="current /attempts implementation uses MySQL-specific upsert; "
           "skip this end-to-end flow on SQLite test DB.",
)
def test_attempt_flow_updates_dashboard_and_achievements(db: Session, client: TestClient) -> None:
    """
    When a user answers one question correctly:
    - /attempts records the attempt
    - /dashboard/year_mastery returns mastery > 0
    - /achievements has a module-related achievement (“Done and Dust-ed”) with level > 0
    """
    user, token = create_user_and_session(db)
    module, concept, question = create_module_concept_question(
        db, year=user.grade_level or 6
    )

    # 1) User answers the question correctly
    resp_attempt = client.post(
        "/attempts",
        params={"token": token},
        json={"question_id": question.id, "answer": question.correct_answer},
    )
    assert resp_attempt.status_code == 200
    body = resp_attempt.json()
    assert body["ok"] is True
    assert body["correct"] is True

    # 2) Dashboard year mastery
    resp_dash = client.get(
        "/dashboard/year_mastery",
        params={
            "token": token,
            "curriculum": module.curriculum_code,
            "year": module.year_level,
        },
    )
    assert resp_dash.status_code == 200
    dash_json = resp_dash.json()
    assert dash_json["ok"] is True
    assert dash_json["mastery"] > 0.0

    # 3) Achievements endpoint: at least the module achievement should have progress
    resp_ach = client.get("/achievements", params={"token": token})
    assert resp_ach.status_code == 200
    ach_json = resp_ach.json()
    assert ach_json["ok"] is True

    items = ach_json["items"]
    done = next(i for i in items if i["id"] == "done_and_dusted")
    assert done["currentLevel"] >= 1


# ======================================================================
# Scenario 2: Practice reports → Achievements (100% / 0%)
# ======================================================================

def test_practice_history_scores_contribute_to_achievements(
    db: Session, client: TestClient
) -> None:
    """
    For the same user:
    - Submit a 100% practice report → Decimal Point Perfect = True
    - Then submit a 0% report → Factor Zero = True
    """
    user, token = create_user_and_session(db)
    module, concept, question = create_module_concept_question(
        db, year=user.grade_level or 6
    )

    # 1) Submit a 100% correct practice report
    payload_100 = {
        "module_id": module.id,
        "worksheet_id": "e2e_ws_100",
        "curriculum": module.curriculum_code,
        "year": module.year_level,
        "correct_count": 5,
        "total_count": 5,
        "score_percentage": 100,
        "time_ms": 60000,
        "items": [
            {"question_id": question.id, "user_answer": "B", "is_correct": True}
        ],
    }

    resp_create = client.post(
        "/practice_history",
        params={"token": token},
        json=payload_100,
    )
    assert resp_create.status_code == 200
    body = resp_create.json()
    assert body["ok"] is True
    assert isinstance(body["id"], int)

    # 2) Then submit a 0% practice report
    payload_0 = dict(payload_100)
    payload_0["worksheet_id"] = "e2e_ws_0"
    payload_0["correct_count"] = 0
    payload_0["score_percentage"] = 0
    payload_0["items"] = [
        {"question_id": question.id, "user_answer": "C", "is_correct": False}
    ]

    resp_create2 = client.post(
        "/practice_history",
        params={"token": token},
        json=payload_0,
    )
    assert resp_create2.status_code == 200
    body2 = resp_create2.json()
    assert body2["ok"] is True

    # 3) Achievements endpoint: check worksheet-related achievements
    resp_ach = client.get("/achievements", params={"token": token})
    assert resp_ach.status_code == 200
    ach = resp_ach.json()
    assert ach["ok"] is True

    items = ach["items"]

    def find(aid: str) -> dict:
        return next(i for i in items if i["id"] == aid)

    decimal = find("decimal_point_perfect")
    factor_zero = find("factor_zero")

    assert decimal["achieved"] is True
    assert factor_zero["achieved"] is True


# ======================================================================
# Scenario 3: Multi-day logins → Dashboard login dates + login achievements
# ======================================================================

def test_login_dates_and_login_achievements(
    db: Session, client: TestClient
) -> None:
    """
    Insert 5 login dates within 7 days for the same user:
    - /dashboard/logins returns those dates
    - /achievements has Daily Driver and Count me in set to True
    """
    user, token_main = create_user_and_session(db)

    # Fix the existing session's created_at to day 6, and insert 4 more earlier days
    base_date = datetime(2024, 1, 1, 8, 0, 0)

    sessions = db.query(UserSession).filter(UserSession.user_id == user.id).all()
    if sessions:
        sessions[0].created_at = base_date + timedelta(days=6)
        sessions[0].expires_at = sessions[0].created_at + timedelta(days=7)
    else:
        s = UserSession(
            user_id=user.id,
            token=token_main,
            created_at=base_date + timedelta(days=6),
            expires_at=base_date + timedelta(days=13),
        )
        db.add(s)

    # Insert 4 additional login days: day 0, 1, 2, 3
    for offset in [0, 1, 2, 3]:
        s = UserSession(
            user_id=user.id,
            token=f"{token_main}-extra-{offset}",
            created_at=base_date + timedelta(days=offset),
            expires_at=base_date + timedelta(days=offset + 7),
        )
        db.add(s)

    db.commit()

    # 1) Dashboard login dates list
    resp_logins = client.get("/dashboard/logins", params={"token": token_main})
    assert resp_logins.status_code == 200
    logins_json = resp_logins.json()
    assert logins_json["ok"] is True
    dates = logins_json["dates"]
    # At least 5 distinct login dates
    assert len(set(dates)) >= 5

    # 2) Achievements endpoint: Daily Driver + Count me in
    resp_ach = client.get("/achievements", params={"token": token_main})
    assert resp_ach.status_code == 200
    ach_items = resp_ach.json()["items"]

    daily = next(i for i in ach_items if i["id"] == "daily_driver")
    count_me_in = next(i for i in ach_items if i["id"] == "count_me_in")

    assert count_me_in["achieved"] is True
    assert daily["achieved"] is True