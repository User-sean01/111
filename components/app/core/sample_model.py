import os
from typing import Optional
import google.generativeai as genai


# API key must come from environment (GOOGLE_API_KEY or GEMINI_API_KEY).
# No local fallback to avoid committing secrets.
LOCAL_GEMINI_API_KEY: str = ""

_GENAI_CONFIGURED: bool = False


def _resolve_api_key() -> str:
    key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
    if not key:
        key = LOCAL_GEMINI_API_KEY or ""
    if not key:
        raise ValueError(
            "Missing Gemini API key. Set env GOOGLE_API_KEY or provide LOCAL_GEMINI_API_KEY in core/sample_model.py"
        )
    return key


def configure_genai() -> None:
    global _GENAI_CONFIGURED
    if _GENAI_CONFIGURED:
        return
    api_key = _resolve_api_key()
    genai.configure(api_key=api_key)
    _GENAI_CONFIGURED = True


def get_model(model_name: str, system_instruction: Optional[str] = None) -> genai.GenerativeModel:
    configure_genai()
    if system_instruction:
        return genai.GenerativeModel(model_name=model_name, system_instruction=system_instruction)
    return genai.GenerativeModel(model_name=model_name)
