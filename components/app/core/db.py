from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.engine import url as sa_url
from pathlib import Path

from .config import settings


def _ensure_sqlite_dir(db_url: str) -> None:
    """
    Ensure the directory for a SQLite database file exists.

    If the backend is SQLite and the database path is relative,
    resolve it against the current working directory and create
    the parent directory if needed.
    """
    u = sa_url.make_url(db_url)
    if u.get_backend_name().startswith("sqlite") and u.database:
        p = Path(u.database)
        if not p.is_absolute():
            p = Path.cwd() / p
        p.parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir(settings.database_url)

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


def init_db() -> None:
    # Make sure all models are imported so that they are registered on Base.metadata
    from ..models import user, session, profile, email_verification, password_reset  # noqa: F401
    from ..models import module, concept, question, dashboard  # noqa: F401
    from ..models import chat  # noqa: F401

    # Additionally, try to import optional tables (e.g. practice history)
    try:
        from ..models import practice_history  # noqa: F401
    except Exception:
        # If the optional model does not exist, just skip it
        pass

    if settings.create_tables:
        Base.metadata.create_all(bind=engine)