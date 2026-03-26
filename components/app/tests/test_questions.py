from __future__ import annotations
from datetime import datetime
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.models.user import User
from app.models.session import Session as UserSession
from app.models.question import Question


# --------- Helper: create user + session / token ---------

def create_user_and_token(db: Session) -> tuple[User, str]:
    user = User(
        email="questions_tester@example.com",
        username="questions_tester@example.com",
        password_hash="dummy-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = "test-token-questions"
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()
    return user, token


def create_concept(db: Session, concept_id: int = 1001) -> int:
    """
    Insert a minimal record into the concepts table.
    If your concepts table has more/different columns, adjust the INSERT accordingly.
    """
    db.execute(
        text(
            """
            INSERT INTO concepts (id, module_id, concept_code, topic)
            VALUES (:id, :mid, :code, :topic)
            """
        ),
        {
            "id": concept_id,
            "mid": 1,  # If there's a FK to modules, use a valid or dummy id (SQLite doesn't enforce FK by default)
            "code": "NCY4.TEST",
            "topic": "Test Topic",
        },
    )
    db.commit()
    return concept_id


# ===================================================================
# list_questions integration tests: auth + normal behavior + options/has_image
# ===================================================================

def test_list_questions_requires_token(client: TestClient):
    """
    Without token / Authorization, _jwt returns 401 'token required'.
    """
    resp = client.get("/questions", params={"concept_id": 1})
    assert resp.status_code == 401
    body = resp.json()
    assert body["detail"] == "token required"


def test_list_questions_invalid_token_unauthorized(client: TestClient):
    """
    Token is present, but no matching session in DB → 401 'unauthorized'.
    """
    resp = client.get(
        "/questions",
        params={"concept_id": 1, "token": "bad-token"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "unauthorized"


def test_list_questions_basic_ok(client: TestClient, db: Session):
    """
    Normal case: valid token + one regular question.
    - Returns ok=True
    - items contains that question
    - concept_code/topic are read from the concepts table
    """
    user, token = create_user_and_token(db)
    concept_id = create_concept(db)

    q = Question(
        concept_id=concept_id,
        question_type="multiple_choice",
        difficulty=2,
        question_text="What is 2 + 3?",
        options_json=json.dumps({"A": "4", "B": "5"}),
        correct_answer="B",
        learning_objective="NCY4.TEST.01",
        generate_diagram=0,
    )
    db.add(q)
    db.commit()
    db.refresh(q)

    resp = client.get(
        "/questions",
        params={"concept_id": concept_id, "token": token},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    items = data["items"]
    assert len(items) == 1

    item = items[0]
    assert item["question_id"] == q.id
    assert item["type"] == "multiple_choice"
    assert item["text"] == "What is 2 + 3?"
    # options parsed from options_json
    assert item["options"] == {"A": "4", "B": "5"}
    # Metadata from concepts table
    assert item["concept_id"] == concept_id
    assert item["concept_code"] == "NCY4.TEST"
    assert item["topic"] == "Test Topic"
    # No image
    assert item["has_image"] is False


def test_list_questions_true_false_auto_options(client: TestClient, db: Session):
    """
    true_false questions:
    - If options_json is None → auto-fill True/False
    - If options_json is "{}" or cannot be parsed → also auto-fill True/False
    """
    user, token = create_user_and_token(db)
    concept_id = create_concept(db)

    # case1: no options_json
    q1 = Question(
        concept_id=concept_id,
        question_type="true_false",
        difficulty=1,
        question_text="The sum of 2 and 3 is 5.",
        options_json=None,
        correct_answer="True",
    )
    db.add(q1)

    # case2: options_json is "{}"
    q2 = Question(
        concept_id=concept_id,
        question_type="true_false",
        difficulty=1,
        question_text="2 is greater than 5.",
        options_json="{}",
        correct_answer="False",
    )
    db.add(q2)

    db.commit()

    resp = client.get(
        "/questions",
        params={"concept_id": concept_id, "token": token, "limit": 10},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]

    # Avoid relying on SQL row order; use a dict keyed by question_id
    by_id = {it["question_id"]: it for it in items}
    opts1 = by_id[q1.id]["options"]
    opts2 = by_id[q2.id]["options"]

    assert set(opts1.keys()) == {"True", "False"}
    assert opts1["True"] == "True"
    assert opts1["False"] == "False"

    assert set(opts2.keys()) == {"True", "False"}
    assert opts2["True"] == "True"
    assert opts2["False"] == "False"


def test_list_questions_has_image_flag(client: TestClient, db: Session):
    """
    has_image is True when:
    - image_data is not empty
    - generate_diagram == 1
    """
    user, token = create_user_and_token(db)
    concept_id = create_concept(db)

    # Simulate the leading bytes of a PNG
    fake_png = b"\x89PNG\r\n\x1a\nxxxx"

    q = Question(
        concept_id=concept_id,
        question_type="multiple_choice",
        difficulty=1,
        question_text="Look at the diagram and answer.",
        options_json=None,
        correct_answer="A",
        generate_diagram=1,
        image_data=fake_png,
    )
    db.add(q)
    db.commit()
    db.refresh(q)

    resp = client.get(
        "/questions",
        params={"concept_id": concept_id, "token": token},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["question_id"] == q.id
    assert items[0]["has_image"] is True


# ===================================================================
# get_question_image integration tests: auth + 404 + MIME type
# ===================================================================

def test_get_question_image_requires_token(client: TestClient):
    """
    No token / Authorization → 401 immediately.
    """
    resp = client.get("/questions/123/image")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_get_question_image_404_when_no_image(client: TestClient, db: Session):
    """
    Question exists but image_data is None → 404 'image not found'.
    """
    user, token = create_user_and_token(db)
    concept_id = create_concept(db)

    q = Question(
        concept_id=concept_id,
        question_type="multiple_choice",
        difficulty=1,
        question_text="No image question",
        options_json=None,
        correct_answer="A",
        generate_diagram=0,
        image_data=None,
    )
    db.add(q)
    db.commit()
    db.refresh(q)

    resp = client.get(f"/questions/{q.id}/image", params={"token": token})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "image not found"


@pytest.mark.parametrize(
    "data, expected_mime",
    [
        (b"\x89PNG\r\n\x1a\nxxxx", "image/png"),
        (b"\xFF\xD8\xFF\xE0xxxx", "image/jpeg"),
        (b"GIF8xxxx", "image/gif"),
    ],
)
def test_get_question_image_binary_and_mime(
    client: TestClient,
    db: Session,
    data: bytes,
    expected_mime: str,
):
    """
    When image_data exists:
    - status code is 200
    - response body equals the binary stored in DB
    - Content-Type is inferred from magic bytes as jpeg/png/gif
    """
    user, token = create_user_and_token(db)
    concept_id = create_concept(db)

    q = Question(
        concept_id=concept_id,
        question_type="multiple_choice",
        difficulty=1,
        question_text="Image question",
        options_json=None,
        correct_answer="A",
        generate_diagram=1,
        image_data=data,
    )
    db.add(q)
    db.commit()
    db.refresh(q)

    resp = client.get(f"/questions/{q.id}/image", params={"token": token})
    assert resp.status_code == 200
    assert resp.content == data
    assert resp.headers["content-type"] == expected_mime