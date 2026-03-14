from app.core import db as db_module
from app.core import config as config_module


def test_ensure_sqlite_dir_creates_parent(tmp_path, monkeypatch):
    """
    Given a sqlite:/// URL, _ensure_sqlite_dir should automatically create the parent directory.
    """
    # Change the current working directory to the temp folder to avoid affecting the real project directory
    monkeypatch.chdir(tmp_path)

    # Build a sqlite DB file path that does not exist yet
    db_path = tmp_path / "nested" / "sub" / "test_app.db"
    url = f"sqlite:///{db_path}"

    # Before calling, the parent directory should not exist
    assert not db_path.parent.exists()

    # Call the function under test: it should automatically create the parent directory
    db_module._ensure_sqlite_dir(url)

    # After calling, the parent directory should exist
    assert db_path.parent.exists()


def test_init_db_creates_tables_when_flag_true(monkeypatch):
    """
    Hybrid integration/unit test:
    - Force settings.create_tables = True
    - Call init_db()
    - Check that Base.metadata includes core tables (users / questions, etc.)
    """
    # Force the global settings.create_tables flag to True
    monkeypatch.setattr(config_module.settings, "create_tables", True, raising=False)

    # Call the initialization function (it imports models and creates tables when the flag is True)
    db_module.init_db()

    # Read registered table names from Base.metadata
    tables = db_module.Base.metadata.tables

    # These table names come from your actual models (User / Question)
    assert "users" in tables
    assert "questions" in tables