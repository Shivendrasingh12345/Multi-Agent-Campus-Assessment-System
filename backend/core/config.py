"""
Environment-based application configuration using Pydantic Settings.
"""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_SQLITE_URL = f"sqlite:///{(ROOT_DIR / 'data' / 'phase1_campus.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Multi-Agent Campus Assessment System"
    app_env: str = "development"
    debug: bool = False

    # PostgreSQL in Docker/Production; falls back to local SQLite if unset
    database_url: str = DEFAULT_SQLITE_URL

    # Security & JWT
    jwt_secret_key: str = "change-me-in-production-use-32-plus-char-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Cookies & CSRF
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    refresh_cookie_name: str = "campus_refresh_token"
    csrf_cookie_name: str = "campus_csrf_token"
    csrf_header_name: str = "X-CSRF-Token"

    # Restricted CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Login rate limiting
    login_rate_limit_max_attempts: int = 10
    login_rate_limit_window_seconds: int = 300

    # Phase 3 AI Multi-Agent Engine Configuration
    ai_provider: str = "deterministic"  # deterministic | openai | gemini | ollama
    ai_model: str = "deterministic-rubric-v1"
    openai_api_key: str = ""
    google_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    redis_url: str = "redis://localhost:6379/0"
    ai_max_retries: int = 3
    ai_request_timeout: int = 30
    ai_max_concurrent_jobs: int = 5
    ai_max_questions: int = 20
    ai_daily_token_limit: int = 250000
    ai_checkpoint_db: str = str((ROOT_DIR / "data" / "langgraph_checkpoints.db").as_posix())
    langsmith_tracing: bool = False

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache()
def get_settings() -> Settings:
    return Settings()
