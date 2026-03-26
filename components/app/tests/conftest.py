import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

# 1. Project root directory
ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# 2. Test SQLite DB
TEST_DB_PATH = ROOT_DIR / "tests" / "test_app.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ.setdefault("CREATE_TABLES", "true")

# 3. Import Base / engine / SessionLocal / app
from app.core.db import Base, engine, SessionLocal
from app.main import app

# 4. Import commonly used models so these tables are included in create_all
from app.models.user import User
from app.models.session import Session as UserSession
from app.models.email_verification import EmailVerification
from app.models.password_reset import PasswordReset
from app.models.profile import UserProfile
from app.models.question import Question
from app.models.practice_history import PracticeHistory
from app.models.chat import ChatHistory
from app.models.module import Module
from app.models.concept import Concept


# 5. Session-scoped: rebuild schema once for the whole test run
@pytest.fixture(scope="session", autouse=True)
def setup_database():
    # Remove old test DB file to ensure a clean schema
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()

    # Create tables defined by ORM models
    Base.metadata.create_all(bind=engine)

    # If some tables don't have ORM models, manually create key tables here (example)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            selected TEXT,
            correct INTEGER NOT NULL,
            score REAL NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """
            )
        )
        conn.execute(
            text(
                """
        CREATE TABLE IF NOT EXISTS user_concept_mastery (
            user_id INTEGER NOT NULL,
            concept_id INTEGER NOT NULL,
            mastery REAL NOT NULL,
            confidence REAL,
            status TEXT,
            last_practiced_at DATETIME,
            PRIMARY KEY (user_id, concept_id)
        );
        """
            )
        )
        conn.execute(
            text(
                """
        CREATE TABLE IF NOT EXISTS user_achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            achievement_id TEXT NOT NULL,
            achieved_at DATETIME,
            current_level INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """
            )
        )
        # If modules / concepts have no ORM models, they can be created similarly here

    yield


# 6. Provide a DB Session for tests
@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


# 7. FastAPI TestClient
@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# 8. Auto-clean dynamic tables before each test to avoid UNIQUE / dirty-data issues
@pytest.fixture(autouse=True)
def clean_dynamic_tables(db):
    tables = [
        "user_achievements",
        "chat_attempts",
        "user_concept_mastery",
        "attempts",
        "practice_history",
        "sessions",
        "chat_history",
        "user_profiles",
        "users",
    ]
    for t in tables:
        try:
            db.execute(text(f"DELETE FROM {t}"))
        except OperationalError:
            # If the table does not exist, just skip it
            pass
    db.commit()
    yield
