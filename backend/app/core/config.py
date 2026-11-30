"""All settings in one place. Values come from backend/.env (or environment variables)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # AI model (Ollama)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:8b"
    llm_timeout_seconds: int = 300
    llm_temperature: float = 0.1
    llm_max_context_chars: int = 12000

    # Repository import
    data_dir: str = "data"                      # downloaded repos live in backend/data/repos
    github_api_base: str = "https://api.github.com"
    clone_depth: int = 50                       # how many recent commits to download
    clone_timeout_seconds: int = 120
    max_repo_size_mb: int = 1000                # size reported by GitHub (full history)


@lru_cache
def get_settings() -> Settings:
    return Settings()
