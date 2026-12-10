"""Application configuration loaded from environment variables (.env supported)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR.parent / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Quantum Nexus"
    environment: str = "development"

    database_url: str = "postgresql+psycopg://nexus:nexus_dev_pw@localhost:5432/quantum_nexus"

    # JWT session secret. MUST be overridden outside local development.
    jwt_secret: str = "dev-only-change-me-please-0123456789abcdef"
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 480
    cookie_secure: bool = False

    # Fernet key used to encrypt ML-DSA private keys at rest. Generated if empty (dev only).
    key_encryption_key: str = ""

    cors_origins: str = "http://localhost:3000"
    storage_dir: str = str(BASE_DIR / "storage")
    max_upload_mb: int = 10

    # Background drift monitor interval (minutes). 0 disables the scheduler.
    drift_scan_interval_minutes: int = 360

    # Provider-independent AI configuration (works deterministically when no API key is set)
    ai_provider: str = "auto"  # auto | deterministic | openai | anthropic | gemini | local
    ai_timeout_seconds: int = 20
    ai_max_retries: int = 2
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    local_llm_endpoint: str = ""
    local_llm_model: str = "llama3.1"

    # Rate limiting
    login_rate_limit_per_minute: int = 10
    api_rate_limit_per_minute: int = 600

    # Optional QpiAI Opt endpoint — not used unless configured AND an adapter is implemented.
    qpiai_opt_endpoint: str = ""
    qpiai_opt_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
