from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.session import Session as UserSession
from app.models.module import Module
from app.models.concept import Concept
from app.models.question import Question


# -------------------------------------------------------------------
# Utility: create a user + session so we can easily get a token
# -------------------------------------------------------------------

def create_user_and_session(
    db: Session,
    email: str = "attempt_user@example.com",
    token: str = "attempt-token",
) -> tuple[User, str]:
    user = User(
        email=email,
        username=email,
        password_hash="dummy-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    sess = UserSession(
        user_id=user.id,
        token=token,
        created_at=datetime.utcnow(),
    )
    db.add(sess)
    db.commit()
    return user, token


def create_concept_and_question(
    db: Session,
    qtype: str,
    correct_answer: str,
    difficulty: int = 2,
    options: dict[str, str] | None = None,
) -> Question:
    """Create minimal module / concept / question objects for integration tests."""

    module = Module(
        module_name="Test Module",
        curriculum_code="NC",
        year_level=5,
    )
    db.add(module)
    db.commit()
    db.refresh(module)

    concept = Concept(
        module_id=module.id,
        concept_code="NCY5.TEST",
        topic="Test Topic",
    )
    db.add(concept)
    db.commit()
    db.refresh(concept)

    q = Question(
        concept_id=concept.id,
        question_type=qtype,
        difficulty=difficulty,
        question_text="Dummy question",
        options_json=json.dumps(options) if options is not None else None,
        correct_answer=correct_answer,
        explanation="Because of math.",
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return q


# -------------------------------------------------------------------
# I. /attempts endpoint integration tests (aligned with current implementation)
# -------------------------------------------------------------------

def test_submit_attempt_requires_token(client):
    """
    No token provided → 401 'token required'.
    """
    resp = client.post("/attempts", json={"question_id": 1, "answer": "True"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_submit_attempt_invalid_token(client):
    """
    Token has no corresponding session → 401 'unauthorized'.
    """
    resp = client.post(
        "/attempts?token=bad-token",
        json={"question_id": 1, "answer": "True"},
    )
    # Note: JWT layer first calls _jwt; then, if no session found → 'unauthorized'
    assert resp.status_code == 401
    assert resp.json()["detail"] in ("unauthorized", "token required")


def test_submit_attempt_question_not_found(client, db: Session):
    """
    Non-existent question_id → 404 'question not found'.
    """
    user, token = create_user_and_session(db)
    resp = client.post(
        "/attempts",
        params={"token": token},
        json={"question_id": 999999, "answer": "anything"},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "question not found"


def test_submit_attempt_true_false_correct_updates_mastery(client, db: Session):
    """
    For a true_false question:
    - Correct answer → correct=True, score=1.0
    - Insert one row into attempts table
    - user_concept_mastery for that concept has mastery > 0
      (if this is the only question, it should be 1)
    """
    user, token = create_user_and_session(db)

    q = create_concept_and_question(
        db,
        qtype="true_false",
        correct_answer="true",
        difficulty=2,
        options={"True": "True", "False": "False"},
    )
    concept_id = q.concept_id

    resp = client.post(
        "/attempts",
        params={"token": token},
        json={"question_id": q.id, "answer": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["correct"] is True
    assert data["score"] == pytest.approx(1.0)

    # Returned concept info should match
    concept = data["concept"]
    assert concept["concept_id"] == concept_id
    # As long as this field exists, it's fine (doesn't have to be non-null)
    assert "learning_objective" in concept

    # options should echo True/False
    assert data["options"] == {"True": "True", "False": "False"}

    # Check that attempts table has a record
    row = db.execute(
        "SELECT COUNT(*) AS c FROM attempts "
        "WHERE user_id=:uid AND question_id=:qid",
        {"uid": user.id, "qid": q.id},
    ).mappings().first()
    assert row and row["c"] >= 1

    # Check that user_concept_mastery has been updated
    mrow = db.execute(
        "SELECT mastery FROM user_concept_mastery "
        "WHERE user_id=:uid AND concept_id=:cid",
        {"uid": user.id, "cid": concept_id},
    ).mappings().first()
    assert mrow is not None
    assert 0.0 <= float(mrow["mastery"]) <= 1.0
    # With only this one question and answered correctly, it is typically 1.0
    assert float(mrow["mastery"]) == pytest.approx(1.0)


def test_submit_attempt_true_false_incorrect(client, db: Session):
    """
    For a true_false question answered incorrectly:
    - correct=False, score=0.0
    - mastery must not become 1 because of a wrong attempt (0 or <1 is fine)
    """
    user, token = create_user_and_session(db)

    q = create_concept_and_question(
        db,
        qtype="true_false",
        correct_answer="true",
        difficulty=2,
        options={"True": "True", "False": "False"},
    )
    concept_id = q.concept_id

    resp = client.post(
        "/attempts",
        params={"token": token},
        json={"question_id": q.id, "answer": "false"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["correct"] is False
    assert data["score"] == 0.0

    # Check user_concept_mastery: mastery ∈ [0,1], and in current implementation usually 0
    mrow = db.execute(
        "SELECT mastery FROM user_concept_mastery "
        "WHERE user_id=:uid AND concept_id=:cid",
        {"uid": user.id, "cid": concept_id},
    ).mappings().first()
    assert mrow is not None
    mval = float(mrow["mastery"])
    assert 0.0 <= mval <= 1.0
    assert mval == pytest.approx(0.0)


def test_submit_attempt_mcq_correct_and_options_echo(client, db: Session):
    """
    For an mcq question:
    - Answer matches correct_answer
    - Returned options equals parsed options_json
    """
    user, token = create_user_and_session(db)

    options = {"A": "1", "B": "2", "C": "3"}
    q = create_concept_and_question(
        db,
        qtype="mcq",
        correct_answer="B",
        options=options,
    )

    resp = client.post(
        "/attempts",
        params={"token": token},
        json={"question_id": q.id, "answer": "B"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["correct"] is True
    assert data["score"] == 1.0
    assert data["options"] == options


def test_submit_attempt_answer_object_content_field(client, db: Session):
    """
    When answer is passed as an object {type, content},
    _to_answer_text should correctly extract content.
    """
    user, token = create_user_and_session(db)

    q = create_concept_and_question(
        db,
        qtype="true_false",
        correct_answer="true",
        options={"True": "True", "False": "False"},
    )

    payload: dict[str, Any] = {
        "question_id": q.id,
        "answer": {"type": "text", "content": "true"},
    }
    resp = client.post(
        "/attempts",
        params={"token": token},
        json=payload,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["correct"] is True
    assert data["score"] == 1.0