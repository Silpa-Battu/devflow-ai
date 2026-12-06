"""/health: is the backend up, is Ollama reachable, is our model installed?"""
from typing import List, Optional

import httpx
from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter()


def fetch_ollama_models(base_url: str) -> Optional[List[str]]:
    """Return the names of installed Ollama models, or None if Ollama can't be reached."""
    try:
        response = httpx.get(f"{base_url}/api/tags", timeout=3.0)
        response.raise_for_status()
        return [m["name"] for m in response.json().get("models", [])]
    except (httpx.HTTPError, ValueError, KeyError):
        return None


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    models = fetch_ollama_models(settings.ollama_base_url) if settings.ai_enabled else None
    return {
        "status": "ok",
        "ollama": "reachable" if models is not None else "unreachable",
        "model": settings.ollama_model,
        "model_installed": models is not None and settings.ollama_model in models,
        "ai_enabled": settings.ai_enabled,
        "decisions_locked": bool(settings.decision_token),
    }
