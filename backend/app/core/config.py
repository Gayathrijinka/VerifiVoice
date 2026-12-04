"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings for VerifiVoice."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VerifiVoice"
    app_env: str = "development"
    app_version: str = "1.0.0"
    log_level: str = "INFO"

    database_url: str = f"sqlite:///{(BASE_DIR / 'verifivoice.db').as_posix()}"

    batch_size: int = Field(default=250, ge=1, le=2000)
    max_batch_records: int = Field(default=5000, ge=1, le=50000)
    max_transcript_chars: int = Field(default=100_000, ge=100, le=1_000_000)

    enable_ml_classifier: bool = True
    policy_config_path: str = str(
        BASE_DIR / "backend" / "app" / "detection" / "policies.yaml"
    )
    static_dir: str = str(BASE_DIR / "frontend" / "dist")
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> List[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
