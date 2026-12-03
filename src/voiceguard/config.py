"""Application configuration with security-conscious defaults."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    privacy_redact_logs: bool = Field(default=True)

    database_url: str = Field(
        default="sqlite+pysqlite:///./voiceguard_local.db",
        description="SQLAlchemy database URL (PostgreSQL in production/Docker Compose).",
    )

    voiceguard_api_host: str = Field(default="0.0.0.0")
    voiceguard_api_port: int = Field(default=8000, ge=1, le=65535)

    # Security & resource-exhaustion bounds
    voiceguard_max_payload_bytes: int = Field(default=5_242_880, ge=1024, le=52_428_800)
    voiceguard_max_batch_size: int = Field(default=500, ge=1, le=5000)
    voiceguard_max_turns_per_call: int = Field(default=200, ge=1, le=2000)
    voiceguard_max_turn_chars: int = Field(default=4000, ge=64, le=32000)

    voiceguard_active_policy_version: str = Field(default="1.0.0")
    voiceguard_policies_dir: str = Field(default="policies")
    voiceguard_semantic_evaluator: str = Field(default="disabled")

    seed_sample_data: bool = Field(default=False)
    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    )

    @property
    def policies_path(self) -> Path:
        return Path(self.voiceguard_policies_dir)

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
