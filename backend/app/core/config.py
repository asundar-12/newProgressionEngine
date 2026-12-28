from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App
    app_name: str = "Progression Engine"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/progression_engine"

    # Auth
    secret_key: str = "change-this-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 1 day

    # Claude API
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    claude_vision_model: str = "claude-haiku-4-5-20251001"
    explanation_cache_ttl_seconds: int = 86400  # 24 hours

    # Photo workout logging
    photo_max_bytes: int = 8 * 1024 * 1024  # 8MB

    # Rate limiting
    claude_requests_per_minute: int = 20

    # Logging
    log_level: str = "INFO"  # DEBUG | INFO | WARNING | ERROR | CRITICAL

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
