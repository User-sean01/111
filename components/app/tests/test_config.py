from importlib import reload
from app.core.config import Settings
import app.core.config as config_module


# ---------- 1. Test Settings class itself: env vars → fields ----------

def test_database_url_from_env_on_new_instance(monkeypatch):
    """
    Unit test for the Settings class:
    Set the DATABASE_URL environment variable, create a new Settings instance,
    and database_url should equal that value.
    """
    test_url = "mysql+pymysql://user:pass@localhost:3306/test_db?charset=utf8mb4"
    monkeypatch.setenv("DATABASE_URL", test_url)

    settings = Settings()

    assert settings.database_url == test_url


def test_create_tables_bool_from_env_on_new_instance(monkeypatch):
    """
    CREATE_TABLES='true' should be parsed as True.
    """
    monkeypatch.setenv("CREATE_TABLES", "true")

    settings = Settings()

    assert settings.create_tables is True


def test_smtp_config_from_env_on_new_instance(monkeypatch):
    """
    SMTP_* environment variables should be mapped correctly and converted to
    the right types (int / bool / EmailStr).
    """
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "2525")            # str → int
    monkeypatch.setenv("SMTP_USER", "noreply@example.com")
    monkeypatch.setenv("SMTP_PASS", "secret")
    monkeypatch.setenv("SMTP_USE_TLS", "false")        # str → bool False
    monkeypatch.setenv("SMTP_FROM", "noreply@example.com")

    settings = Settings()

    assert settings.smtp_host == "smtp.example.com"
    assert settings.smtp_port == 2525
    assert settings.smtp_user == "noreply@example.com"
    assert settings.smtp_password == "secret"
    assert settings.smtp_use_tls is False
    # smtp_from is of type EmailStr, compare as str
    assert str(settings.smtp_from) == "noreply@example.com"


# ---------- 2. Test module-level global settings: what other modules actually use ----------

def test_module_level_settings_database_url(monkeypatch):
    """
    Reload app.core.config and ensure the module-level settings object
    also reads the current environment variables.
    """
    test_url = "sqlite:///./tests/test_config_module.db"
    monkeypatch.setenv("DATABASE_URL", test_url)
    # Avoid cached settings; force re-import & re-initialization
    reload(config_module)

    settings = config_module.settings

    assert settings.database_url == test_url


def test_module_level_settings_create_tables(monkeypatch):
    """
    Test how module-level settings parses CREATE_TABLES
    (used by init_db to decide whether to create tables).
    """
    monkeypatch.setenv("CREATE_TABLES", "true")
    reload(config_module)

    settings = config_module.settings

    assert settings.create_tables is True


def test_module_level_settings_defaults_when_no_env(monkeypatch):
    """
    When DATABASE_URL / CREATE_TABLES are not set,
    module-level settings should fall back to defaults:
    - database_url uses the default MySQL connection string
      (starting with mysql+pymysql://)
    - create_tables defaults to False
    """
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("CREATE_TABLES", raising=False)

    reload(config_module)
    settings = config_module.settings

    # Default values: the MySQL URL defined in Settings
    assert settings.database_url.startswith("mysql+pymysql://")
    assert settings.create_tables is False