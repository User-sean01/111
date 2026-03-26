from __future__ import annotations
import json
import random
from datetime import datetime
import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.core.db import engine
from app.models.user import User
from app.models.session import Session as UserSession
from app.models.module import Module
from app.models.concept import Concept
from app.models.question import Question

# -------------------------------------------------------------------
# Fix missing MySQL RAND() in SQLite:
# Register a RAND() function for SQLite so ORDER BY RAND() won't fail
# -------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def ensure_sqlite_rand():
    """
    When tests run on SQLite, register RAND() → random.random().
    On MySQL this will have no effect (create_function may not exist and is ignored).
    """
    try:
        # Attach RAND to the current connection
        conn = engine.raw_connection()
        try:
            conn.create_function("RAND", 0, lambda: random.random())
        finally:
            conn.close()

        # Ensure subsequent new connections also have RAND
        @event.listens_for(engine, "connect")
        def add_rand(dbapi_connection, connection_record):  # type: ignore[unused-ignore]
            try:
                dbapi_connection.create_function("RAND", 0, lambda: random.random())
            except Exception:
                pass
    except Exception:
        # Ignore for non-SQLite (or any other failure)
        pass


# -------------------------------------------------------------------
# Helper: create a user + token (Session)
# -------------------------------------------------------------------

def create_user_and_token(db: Session, email: str = "worksheet_tester@example.com") -> tuple[User, str]:
    user = User(
        email=email,
        username=email,
        password_hash="dummy-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = f"token-{email}"
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()
    return user, token


def create_module_and_concept(db: Session) -> tuple[Module, Concept]:
    """
    Create a minimal Module + Concept pair for worksheet tests.
    Field names follow your SQL: module_name, curriculum_code, year_level, concept_code, topic.
    """
    module = Module(
        module_name="Test Module",
        curriculum_code="NC",
        year_level=4,
    )
    db.add(module)
    db.commit()
    db.refresh(module)

    concept = Concept(
        module_id=module.id,
        concept_code=f"NCY4.TEST.{module.id}",
        topic="Test Topic",
        learning_objective="Understand and apply the topic in simple problems.",
    )
    db.add(concept)
    db.commit()
    db.refresh(concept)

    return module, concept


# ===================================================================
# /worksheet/generate — error branch tests
# ===================================================================

def test_generate_worksheet_requires_token(client):
    """
    No token / Authorization → 401 'token required' (raised by _jwt).
    """
    resp = client.post("/worksheet/generate", json={"module_id": 1})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_generate_worksheet_invalid_token(client):
    """
    Token provided but no matching session in the DB → 401 'Invalid token'.
    """
    resp = client.post(
        "/worksheet/generate?token=bad-token",
        json={"module_id": 1},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid token"


def test_generate_worksheet_missing_module_id(client, db: Session):
    """
    Valid token but no module_id in payload → 400 'module_id is required'.
    """
    _, token = create_user_and_token(db)

    resp = client.post(
        "/worksheet/generate",
        params={"token": token},
        json={},  # no module_id
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "module_id is required"


def test_generate_worksheet_question_types_must_be_list(client, db: Session):
    """
    If question_types exists but is not a list → 400 'question_types must be a list'.
    (Note: this check happens before any DB queries.)
    """
    _, token = create_user_and_token(db)

    resp = client.post(
        "/worksheet/generate",
        params={"token": token},
        json={
            "module_id": 123,
            "question_types": "mcq",  # wrong type: not a list
        },
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "question_types must be a list"


def test_generate_worksheet_no_concepts_404(client, db: Session):
    """
    module_id exists, but there are no concepts under that module →
    404 'No concepts found for this module'.
    """
    _, token = create_user_and_token(db)
    # Do not insert any concepts; just use some module_id
    resp = client.post(
        "/worksheet/generate",
        params={"token": token},
        json={"module_id": 9999},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "No concepts found for this module"


# ===================================================================
# /worksheet/generate — happy path (integration tests)
# ===================================================================

def test_generate_worksheet_happy_path(client, db: Session):
    """
    Normal worksheet generation:
    - One concept under a module, 3 questions per difficulty, up to 12 questions total.
    - Response contains basic question fields, auto-generated True/False options,
      and a has_image flag.
    """
    _, token = create_user_and_token(db)
    module, concept = create_module_and_concept(db)

    # Create 4 difficulty levels, 3 questions each (12 total)
    # For difficulty 4, make a true_false question without options_json
    # to verify auto-generated True/False options.
    fake_png = b"\x89PNG\r\n\x1a\nxxxx"  # used for has_image test
    for difficulty in range(1, 5):
        for i in range(3):
            qtype = "multiple_choice"
            options_json = json.dumps({"A": "1", "B": "2"})
            image_data = None
            generate_diagram = 0

            if difficulty == 4:
                qtype = "true_false"
                options_json = None  # triggers auto True/False options
            if difficulty == 2 and i == 0:
                # Create one question with an image
                generate_diagram = 1
                image_data = fake_png

            q = Question(
                concept_id=concept.id,
                question_type=qtype,
                difficulty=difficulty,
                question_text=f"Q{difficulty}-{i}",
                options_json=options_json,
                correct_answer="A",
                generate_diagram=generate_diagram,
                image_data=image_data,
            )
            db.add(q)

    db.commit()

    resp = client.post(
        "/worksheet/generate",
        params={"token": token},
        json={"module_id": module.id},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    # We inserted 4 × 3 questions, and each difficulty uses LIMIT 3 → should get 12 questions
    assert data["total_questions"] == 12
    questions = data["questions"]
    assert len(questions) == 12

    # Check core fields for all questions (do not rely on order)
    for q in questions:
        assert "id" in q
        assert "question_text" in q
        assert "difficulty" in q
        assert 1 <= q["difficulty"] <= 4
        assert "question_type" in q
        assert "concept_code" in q
        assert "topic" in q
        assert q["concept_code"].startswith("NCY4.TEST.")
        assert q["topic"] == "Test Topic"
        assert "has_image" in q

    # true_false questions should have auto-filled options
    tf_questions = [q for q in questions if q["question_type"] == "true_false"]
    assert tf_questions  # at least one true_false question
    for q in tf_questions:
        assert q["options"] is not None
        assert set(q["options"].keys()) == {"True", "False"}

    # At least one question should have has_image=True (we created one at difficulty 2)
    assert any(q["has_image"] for q in questions)


# ===================================================================
# /worksheet/generate_mixed — error branch tests
# ===================================================================

def test_generate_mixed_requires_token(client):
    """
    generate_mixed: no token → 401 'token required'.
    """
    resp = client.post("/worksheet/generate_mixed", json={"module_id": 1})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_generate_mixed_invalid_token(client):
    """
    generate_mixed: invalid token → 401 'Invalid token'.
    """
    resp = client.post(
        "/worksheet/generate_mixed?token=bad-token",
        json={"module_id": 1},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid token"


def test_generate_mixed_missing_module_id(client, db: Session):
    """
    generate_mixed: valid token but missing module_id → 400 'module_id is required'.
    """
    _, token = create_user_and_token(db)

    resp = client.post(
        "/worksheet/generate_mixed",
        params={"token": token},
        json={},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "module_id is required"


def test_generate_mixed_no_questions_for_module(client, db: Session):
    """
    generate_mixed: module has no questions → 404 'No questions found for this module'.
    """
    _, token = create_user_and_token(db)
    # Do not create any questions; just pass some module_id
    resp = client.post(
        "/worksheet/generate_mixed",
        params={"token": token},
        json={"module_id": 9999},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "No questions found for this module"


# ===================================================================
# /worksheet/generate_mixed — happy path (simplified integration test)
# ===================================================================

def test_generate_mixed_happy_path_with_unanswered_questions(client, db: Session):
    """
    Happy path for generate_mixed (simplified):
    - Module has some questions
    - attempts table is empty, so all questions are treated as "unanswered"
    - Should return up to 8 questions, and all question_ids belong to that module
    """
    _, token = create_user_and_token(db)
    module, concept = create_module_and_concept(db)

    # Create 5 questions, all without attempts → all are unanswered
    created_ids = []
    for i in range(5):
        q = Question(
            concept_id=concept.id,
            question_type="mcq",
            difficulty=1,
            question_text=f"Mixed Q{i}",
            options_json=json.dumps({"A": "1", "B": "2"}),
            correct_answer="A",
        )
        db.add(q)
        db.commit()
        db.refresh(q)
        created_ids.append(q.id)

    resp = client.post(
        "/worksheet/generate_mixed",
        params={"token": token},
        json={"module_id": module.id},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True

    total = data["total_questions"]
    questions = data["questions"]

    # Number of questions should be between 1 and min(8, existing question count)
    assert 1 <= total <= min(8, len(created_ids))
    assert len(questions) == total

    # All returned question IDs must be among those we created
    returned_ids = {q["id"] for q in questions}
    assert returned_ids.issubset(set(created_ids))

    # Basic field structure checks
    for q in questions:
        assert "question_text" in q
        assert "difficulty" in q
        assert "question_type" in q
        assert "concept_code" in q
        assert "topic" in q
        assert "has_image" in q

# ===================================================================
# /worksheet/topic_pdf — integration tests
# ===================================================================

def test_topic_pdf_requires_token(client):
    """
    calls end point without token, expect 401 and "token requried"
    """
    resp = client.post("/worksheet/topic_pdf", json={"module_id": 1, "topic": "Test Topic"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_topic_pdf_missing_fields(client, db: Session):
    """
    calls with token but missing module id and topic,
    expect 400 and correct validation messages
    """
    _, token = create_user_and_token(db)

    resp_missing_module = client.post(
        "/worksheet/topic_pdf",
        params={"token": token},
        json={"topic": "Test Topic"},
    )
    assert resp_missing_module.status_code == 400
    assert resp_missing_module.json()["detail"] == "module_id is required"

    resp_missing_topic = client.post(
        "/worksheet/topic_pdf",
        params={"token": token},
        json={"module_id": 1},
    )
    assert resp_missing_topic.status_code == 400
    assert resp_missing_topic.json()["detail"] == "topic is required"


def test_topic_pdf_success_returns_pdf_attachment(client, db: Session):
    """
    verify a valid request successfully returns a downloadable pdf
    """
    _, token = create_user_and_token(db)
    module, concept = create_module_and_concept(db)
    # insert sample questions
    q1 = Question(
        concept_id=concept.id,
        question_type="mcq",
        difficulty=1,
        question_text="What is 2 + 2?",
        options_json=json.dumps({"A": "3", "B": "4"}),
        correct_answer="B",
    )
    q2 = Question(
        concept_id=concept.id,
        question_type="short_answer",
        difficulty=2,
        question_text="Write 10 in words.",
        options_json=None,
        correct_answer="ten",
    )
    #save questions in database
    db.add_all([q1, q2])
    db.commit()
    # generate topic pdf
    resp = client.post(
        "/worksheet/topic_pdf",
        params={"token": token},
        json={"module_id": module.id, "topic": concept.topic},
    )
    # ensure request succeed
    assert resp.status_code == 200

    # response must be a pdf
    assert resp.headers.get("content-type", "").startswith("application/pdf")
    assert "attachment;" in (resp.headers.get("content-disposition", "").lower())
    assert b"%PDF" in resp.content[:8]
    assert len(resp.content) > 100


def test_topic_pdf_no_questions_for_topic_404(client, db: Session):
    """
    calls with valid module but nonexistent topic.
    expect 404 and error message
    """
    _, token = create_user_and_token(db)
    module, _ = create_module_and_concept(db)

    resp = client.post(
        "/worksheet/topic_pdf",
        params={"token": token},
        json={"module_id": module.id, "topic": "Non-Existent Topic"},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "No questions found for this topic"
