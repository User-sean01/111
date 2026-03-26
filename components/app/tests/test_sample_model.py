import pytest
from app.core import sample_model


def test_resolve_api_key_raises_when_missing(monkeypatch: pytest.MonkeyPatch):
    """
    When there is no key in environment variables and LOCAL_GEMINI_API_KEY is empty,
    _resolve_api_key should raise ValueError.
    """
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sample_model.LOCAL_GEMINI_API_KEY = ""

    with pytest.raises(ValueError):
        sample_model._resolve_api_key()


def test_resolve_api_key_uses_env(monkeypatch: pytest.MonkeyPatch):
    """
    GOOGLE_API_KEY should take precedence.
    """
    monkeypatch.setenv("GOOGLE_API_KEY", "env-key-123")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sample_model.LOCAL_GEMINI_API_KEY = ""

    assert sample_model._resolve_api_key() == "env-key-123"


def test_resolve_api_key_uses_local_constant_when_no_env(monkeypatch: pytest.MonkeyPatch):
    """
    When no environment variable is set, fall back to LOCAL_GEMINI_API_KEY.
    """
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sample_model.LOCAL_GEMINI_API_KEY = "local-key-456"

    assert sample_model._resolve_api_key() == "local-key-456"


from app.core import sample_model
import google.generativeai as genai

def test_configure_genai_calls_genai_configure_once(monkeypatch: pytest.MonkeyPatch):
    called = {"n": 0}

    def fake_config(**kwargs):
        called["n"] += 1

    monkeypatch.setattr(genai, "configure", fake_config)

    from app.core.sample_model import configure_genai
    configure_genai()
    configure_genai()

    assert called["n"] == 1


def test_get_model_returns_generative_model(monkeypatch: pytest.MonkeyPatch):
    """
    - Mock configure_genai to avoid actually resolving keys
    - Mock GenerativeModel with a Dummy class
    - Verify model_name and system_instruction arguments
    """
    calls = {"configured": 0}

    def fake_configure():
        calls["configured"] += 1

    monkeypatch.setattr(sample_model, "configure_genai", fake_configure)

    class DummyModel:
        def __init__(self, model_name, system_instruction=None):
            self.model_name = model_name
            self.system_instruction = system_instruction

    monkeypatch.setattr(genai, "GenerativeModel", DummyModel)

    m = sample_model.get_model("gemini-1.5-flash", system_instruction="You are a tutor")

    assert isinstance(m, DummyModel)
    assert m.model_name == "gemini-1.5-flash"
    assert m.system_instruction == "You are a tutor"
    assert calls["configured"] == 1