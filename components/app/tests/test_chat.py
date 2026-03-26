from __future__ import annotations

import base64
from datetime import datetime, timedelta
from typing import Any, Dict, List

import pytest
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.routers import chat, auth
from app.models.user import User
from app.models.session import Session as UserSession
from app.models.chat import ChatHistory


# =====================================================================
# Shared fixture: clear chat-related tables (User / Session / ChatHistory)
# =====================================================================

@pytest.fixture
def db():
    session = SessionLocal()
    # Deletion order: child tables → parent tables
    for model in (ChatHistory, UserSession, User):
        try:
            session.query(model).delete()
        except Exception:
            pass
    session.commit()

    try:
        yield session
    finally:
        session.close()


# For integration tests: create a user + session token
def create_user_and_token(db: Session, email: str = "chatuser@example.com") -> tuple[User, str]:
    max_id = db.query(func.max(User.id)).scalar()
    next_id = (max_id or 0) + 1

    user = User(
        id=next_id,
        email=email,
        username=email,
        password_hash=auth._hash("Password123"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = f"test-token-{user.id}"
    sess = UserSession(user_id=user.id, token=token)
    db.add(sess)
    db.commit()
    return user, token


# =====================================================================
# I. Unit tests: _jwt / _pretty_title / generate_socratic_hint
# =====================================================================

def test_jwt_prefers_token_argument_over_header():
    # Even if Authorization is present, if token arg is non-empty, return token arg
    result = chat._jwt("Bearer header-token", "query-token")
    assert result == "query-token"


def test_jwt_parses_bearer_from_authorization():
    result = chat._jwt("Bearer my-jwt-token", None)
    assert result == "my-jwt-token"


def test_jwt_raises_when_no_token_or_header():
    with pytest.raises(HTTPException) as exc:
        chat._jwt(None, None)
    assert exc.value.status_code == 401
    assert exc.value.detail == "token required"


def test_pretty_title_returns_chat_when_empty():
    assert chat._pretty_title(None) == "Chat"
    assert chat._pretty_title("") == "Chat"


def test_pretty_title_returns_original_when_normal_string():
    assert chat._pretty_title("My Session") == "My Session"


def test_pretty_title_detects_base64_like_and_returns_uploaded_file():
    # Construct a base64 string with length ≥ 40
    blob = base64.b64encode(b"this is a fairly long string for testing base64").decode("utf-8")
    assert len(blob) >= 40
    result = chat._pretty_title(blob)
    assert result == "Uploaded file"


def test_generate_socratic_hint_text_problem_calls_model(monkeypatch):
    """
    Text problem with non-empty content:
    - Should go through get_model().start_chat().send_message()
    - Returns our fake text
    """
    # Fake configure_genai as a no-op
    monkeypatch.setattr(chat, "configure_genai", lambda: None)

    called = {}

    class FakeResponse:
        def __init__(self, txt: str) -> None:
            self.text = txt

    class FakeChat:
        def __init__(self, history: List[Dict[str, Any]]) -> None:
            self.history = history

        def send_message(self, msg: Dict[str, Any]) -> FakeResponse:
            # Record the last message passed in
            called["last_message"] = msg
            # Return fixed text
            parts = msg.get("parts", [])
            # Take the first text part, first 20 characters
            text = ""
            for p in parts:
                if isinstance(p, str):
                    text = p
                    break
            return FakeResponse(f"Hint for: {text[:20]}")

    class FakeModel:
        def __init__(self, *args, **kwargs) -> None:
            self.args = args
            self.kwargs = kwargs

        def start_chat(self, history: List[Dict[str, Any]]) -> FakeChat:
            called["history"] = history
            return FakeChat(history)

    monkeypatch.setattr(chat, "get_model", lambda model_name, system_instruction=None: FakeModel())

    problem = {"type": "text", "content": "Solve 2 + 3"}
    history: List[Dict[str, Any]] = []

    res = chat.generate_socratic_hint(problem, history)

    assert res.startswith("Hint for:")
    # FakeModel.start_chat was called, and history is empty (no prior turns)
    assert "history" in called
    # last_message contains our problem content
    assert "last_message" in called
    last_msg = called["last_message"]
    assert last_msg["role"] == "user"
    # parts should contain at least one text piece
    assert any(isinstance(p, str) and "Solve 2 + 3" in p for p in last_msg["parts"])


def test_generate_socratic_hint_no_text_returns_friendly_message(monkeypatch):
    from app.core import sample_model

    # Turn all external dependencies into no-ops
    monkeypatch.setattr(sample_model, "configure_genai", lambda: None)

    class DummyModel:
        def start_chat(self, history=None):
            class Chat:
                def send_message(self, *args, **kwargs):
                    class Resp:
                        text = "SHOULD_NOT_BE_USED"
                    return Resp()
            return Chat()

    monkeypatch.setattr(sample_model, "get_model", lambda name, system_instruction=None: DummyModel())

    from app.routers.chat import generate_socratic_hint

    problem = {"type": "text", "content": ""}  # no content
    history = []
    msg = generate_socratic_hint(problem, history)
    assert "didn't receive a problem" in msg.lower()


def test_generate_socratic_hint_handles_model_error(monkeypatch):
    """
    When get_model raises, generate_socratic_hint should return a fallback error message.
    """
    monkeypatch.setattr(chat, "configure_genai", lambda: None)
    monkeypatch.setattr(
        chat,
        "get_model",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    problem = {"type": "text", "content": "x + 5 = 9"}
    history: List[Dict[str, Any]] = []

    res = chat.generate_socratic_hint(problem, history)
    assert "i'm having a little trouble" in res.lower()


# =====================================================================
# II. Integration tests: /chat/history series (requires auth)
# =====================================================================

def test_create_history_requires_auth(client):
    resp = client.post("/chat/history")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_create_history_success_with_default_title(client, db: Session):
    user, token = create_user_and_token(db)

    resp = client.post(f"/chat/history?token={token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    hid = data["history_id"]

    h = db.query(ChatHistory).filter_by(id=hid).first()
    assert h is not None
    assert h.user_id == user.id
    assert h.title == "Chat"
    assert h.messages_json == []


def test_create_history_with_custom_title(client, db: Session):
    user, token = create_user_and_token(db)

    resp = client.post(
        f"/chat/history?token={token}",
        params={"title": "My first chat"},
    )
    assert resp.status_code == 200
    hid = resp.json()["history_id"]

    h = db.query(ChatHistory).filter_by(id=hid).first()
    assert h is not None
    assert h.title == "My first chat"


def test_list_history_returns_only_current_user(client, db: Session):
    user1, token1 = create_user_and_token(db, "u1@example.com")
    user2, token2 = create_user_and_token(db, "u2@example.com")

    # Create one history entry for each user
    h1 = ChatHistory(user_id=user1.id, title="U1 history", messages_json=[])
    h2 = ChatHistory(user_id=user2.id, title="U2 history", messages_json=[])
    db.add_all([h1, h2])
    db.commit()

    resp = client.get(f"/chat/history?token={token1}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    items = data["items"]
    # Only see user1's history
    assert len(items) == 1
    assert items[0]["title"] == "U1 history"
    assert items[0]["history_id"] == h1.id


def test_list_history_pretty_title_for_base64(client, db: Session):
    user, token = create_user_and_token(db)

    normal = ChatHistory(user_id=user.id, title="Normal", messages_json=[])
    blob = base64.b64encode(b"this is a long base64 title for testing").decode("utf-8")
    b64_history = ChatHistory(user_id=user.id, title=blob, messages_json=[])
    db.add_all([normal, b64_history])
    db.commit()

    resp = client.get(f"/chat/history?token={token}")
    assert resp.status_code == 200
    items = resp.json()["items"]

    # Sorted by updated_at desc, order is not guaranteed; use a dict to check
    titles = {it["history_id"]: it["title"] for it in items}
    assert titles[normal.id] == "Normal"
    assert titles[b64_history.id] == "Uploaded file"


def test_get_history_not_found_for_other_user(client, db: Session):
    user1, token1 = create_user_and_token(db, "a@example.com")
    user2, token2 = create_user_and_token(db, "b@example.com")

    h2 = ChatHistory(user_id=user2.id, title="U2 only", messages_json=[])
    db.add(h2)
    db.commit()

    resp = client.get(f"/chat/history/{h2.id}?token={token1}")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "not found"


def test_get_history_success(client, db: Session):
    user, token = create_user_and_token(db)
    msgs = [
        {"role": "user", "type": "text", "content": "Hi", "created_at": None},
        {"role": "ai", "type": "text", "content": "Hello", "created_at": None},
    ]
    h = ChatHistory(user_id=user.id, title="Greeting", messages_json=msgs)
    db.add(h)
    db.commit()

    resp = client.get(f"/chat/history/{h.id}?token={token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["history_id"] == h.id
    assert data["title"] == "Greeting"
    assert data["messages"] == msgs


def test_delete_history_not_found(client, db: Session):
    user, token = create_user_and_token(db)
    resp = client.delete(f"/chat/history/999999?token={token}")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "not found"


def test_delete_history_success(client, db: Session):
    user, token = create_user_and_token(db)
    h = ChatHistory(user_id=user.id, title="To delete", messages_json=[])
    db.add(h)
    db.commit()

    resp = client.delete(f"/chat/history/{h.id}?token={token}")
    assert resp.status_code == 200
    assert resp.json()["ok"] is True

    # Verify it was actually deleted
    h2 = db.query(ChatHistory).filter_by(id=h.id).first()
    assert h2 is None


# =====================================================================
# III. /chat/hint (no auth required) + generate_socratic_hint integration
# =====================================================================

def test_chat_hint_uses_generate_socratic_hint(monkeypatch, client):
    called = {}

    def fake_generate(problem, history):
        called["problem"] = problem
        called["history"] = history
        return "This is a mock hint"

    monkeypatch.setattr(chat, "generate_socratic_hint", fake_generate)

    payload = {
        "conversation_id": None,
        "round_id": None,
        "problem": {"type": "text", "content": "What is 3 + 4?"},
        "history": [],
    }

    resp = client.post("/chat/hint", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["hint"] == "This is a mock hint"

    assert called["problem"]["content"] == "What is 3 + 4?"
    assert called["history"] == []


# =====================================================================
# IV. /chat/attempts: Socratic dialogue with history
# =====================================================================

def test_submit_chat_attempt_requires_auth(client):
    payload = {
        "history_id": 1,
        "answer": "2 + 3 = 5",
        "question_id": None,
        "concept_id": None,
    }
    resp = client.post("/chat/attempts", json=payload)
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token required"


def test_submit_chat_attempt_history_not_found(client, db: Session):
    user, token = create_user_and_token(db)

    payload = {
        "history_id": 9999,
        "answer": "2 + 3 = 5",
        "question_id": None,
        "concept_id": None,
    }
    resp = client.post(f"/chat/attempts?token={token}", json=payload)
    assert resp.status_code == 404
    assert resp.json()["detail"] == "history not found"


def test_submit_chat_attempt_text_flow_appends_user_and_ai_and_sets_title(
    client, db: Session, monkeypatch
):
    """
    - Initial messages_json is empty
    - Submit a text answer
    - generate_socratic_hint returns a fixed string
    - ChatHistory.messages_json grows by two messages: user + ai
    - Title is derived from the first non-empty text message (truncated)
    """
    user, token = create_user_and_token(db)

    h = ChatHistory(user_id=user.id, title=None, messages_json=[])
    db.add(h)
    db.commit()

    called = {}

    def fake_generate(problem, history):
        called["problem"] = problem
        called["history"] = history
        return "Mock Socratic hint"

    monkeypatch.setattr(chat, "generate_socratic_hint", fake_generate)

    payload = {
        "history_id": h.id,
        "answer": "2 + 3 = 5",
        "question_id": None,
        "concept_id": None,
        "is_file": False,
        "mime_type": None,
    }

    resp = client.post(f"/chat/attempts?token={token}", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["history_id"] == h.id
    assert data["reply"] == "Mock Socratic hint"

    # Check arguments passed into generate_socratic_hint
    assert called["problem"] == {"type": "text", "content": "2 + 3 = 5"}
    assert called["history"] == []  # no prior history

    # Reload from DB
    h2 = db.query(ChatHistory).filter_by(id=h.id).first()
    assert h2 is not None
    history = h2.messages_json
    assert len(history) == 2

    user_msg, ai_msg = history
    assert user_msg["role"] == "user"
    assert user_msg["type"] == "text"
    assert user_msg["content"] == "2 + 3 = 5"

    assert ai_msg["role"] == "ai"
    assert ai_msg["type"] == "text"
    assert ai_msg["content"] == "Mock Socratic hint"

    # Title is generated from the first non-empty text message
    assert h2.title == "2 + 3 = 5"
    assert h2.updated_at is not None
    assert h2.last_message_at is not None


def test_submit_chat_attempt_file_flow_sets_image_title_and_calls_generate(
    client, db: Session, monkeypatch
):
    """
    - is_file=True and mime_type starts with image/... → first message in this round is a file
    - When there is no text message in the history, title is inferred as "Image problem"
    """
    user, token = create_user_and_token(db)

    # Seed a bit of history so conv_hist is not empty
    init_msgs = [
        {"role": "user", "type": "text", "content": "Previous Q", "created_at": None},
        {"role": "ai", "type": "text", "content": "Previous A", "created_at": None},
    ]
    h = ChatHistory(user_id=user.id, title=None, messages_json=init_msgs)
    db.add(h)
    db.commit()

    called = {}

    def fake_generate(problem, history):
        called["problem"] = problem
        called["history"] = history
        return "Mock from image"

    monkeypatch.setattr(chat, "generate_socratic_hint", fake_generate)

    # We don't need a real base64 image, just a string (generate_socratic_hint will handle it)
    fake_image_b64 = base64.b64encode(b"fake-image-bytes").decode("utf-8")

    payload = {
        "history_id": h.id,
        "answer": fake_image_b64,
        "question_id": None,
        "concept_id": None,
        "is_file": True,
        "mime_type": "image/png",
    }

    resp = client.post(f"/chat/attempts?token={token}", json=payload)
    assert resp.status_code == 200
    assert resp.json()["reply"] == "Mock from image"

    # Check generate_socratic_hint arguments
    assert called["problem"] == {
        "type": "file",
        "content": fake_image_b64,
        "mime_type": "image/png",
    }

    # conv_hist should map previous user/ai turns into user/model pairs
    assert len(called["history"]) == 2
    assert called["history"][0]["role"] == "user"
    assert called["history"][0]["parts"] == ["Previous Q"]
    assert called["history"][1]["role"] == "model"
    assert called["history"][1]["parts"] == ["Previous A"]

    # Now check ChatHistory in DB
    h2 = db.query(ChatHistory).filter_by(id=h.id).first()
    assert h2 is not None
    history = h2.messages_json
    # Original 2 turns + current user file + ai hint
    assert len(history) == 4

    first = history[0]
    # Original first message is still text; this keeps title derived from first non-empty text
    assert h2.title == "Previous Q"

    # To test "file-only history → Image problem", create another history with just the file
    h3 = ChatHistory(user_id=user.id, title=None, messages_json=[])
    db.add(h3)
    db.commit()

    called2 = {}

    def fake_generate2(problem, history):
        called2["problem"] = problem
        called2["history"] = history
        return "Mock file only"

    monkeypatch.setattr(chat, "generate_socratic_hint", fake_generate2)

    payload2 = {
        "history_id": h3.id,
        "answer": fake_image_b64,
        "question_id": None,
        "concept_id": None,
        "is_file": True,
        "mime_type": "image/jpeg",
    }
    resp2 = client.post(f"/chat/attempts?token={token}", json=payload2)
    assert resp2.status_code == 200

    h3_reload = db.query(ChatHistory).filter_by(id=h3.id).first()
    assert h3_reload is not None
    # No text messages at all → infer title as "Image problem" from first file mime_type
    assert h3_reload.title == "Image problem"