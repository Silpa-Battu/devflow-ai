"""All settings in one place. Values come from backend/.env (or environment variables)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


# backend/ folder: .env and data/ are found here wherever the server or CLI is started from
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", str(BACKEND_DIR / ".env")), extra="ignore")

    # AI model (Ollama)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:8b"
    llm_timeout_seconds: int = 300
    llm_temperature: float = 0.1
    llm_max_context_chars: int = 12000          # max diff characters sent per file
    llm_num_ctx: int = 8192                     # model context window (tokens)
    llm_max_output_tokens: int = 800            # cap on answer length (keeps CPU runs bounded)

    # AI code review
    review_max_files: int = 5                   # files reviewed per run (biggest changes first)

    # Public deployment safety (all off by default for local use)
    ai_enabled: bool = True                     # False on hosting without an AI model
    decision_token: str = ""                    # if set, approve/reject requires this token
    rate_limit_per_hour: int = 0                # heavy actions per visitor per hour (0 = no limit)

    # Dashboard (browser) origins allowed to call this API
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Repository import
    data_dir: str = "data"                      # downloaded repos live in backend/data/repos
    github_api_base: str = "https://api.github.com"
    github_token: str = ""                      # optional, read-only; raises API limits, needed for CI logs
    clone_depth: int = 50                       # how many recent commits to download
    clone_timeout_seconds: int = 120
    max_repo_size_mb: int = 1000                # size reported by GitHub (full history)


@lru_cache
def get_settings() -> Settings:
    return Settings()
