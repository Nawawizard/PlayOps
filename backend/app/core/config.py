"""Application configuration loaded from environment variables.

Secrets are never committed: every value below is provided by the hosting
environment (or a local, git-ignored .env file during development).
"""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

INSECURE_DEV_SECRET = "dev-insecure-secret-change-me-0123456789abcdef"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="PLAYOPS_", extra="ignore")

    env: Literal["development", "staging", "production", "test"] = "development"
    app_name: str = "PlayOps"
    database_url: str = "postgresql+psycopg://playops:playops@localhost:5432/playops"
    secret_key: str = INSECURE_DEV_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    timezone: str = "Asia/Jakarta"

    # File storage
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./storage"
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_region: str | None = None
    max_upload_mb: int = 15

    # Connection pool sizing (30-50 concurrent users)
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # Run periodic jobs (reminders, preventive WOs) inside the API process
    run_scheduler: bool = True

    # Login protection
    login_max_attempts: int = 5
    login_lock_minutes: int = 15

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            if v.strip().startswith("["):
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @model_validator(mode="after")
    def check_production_secrets(self) -> "Settings":
        if self.env in ("staging", "production"):
            if self.secret_key == INSECURE_DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError("PLAYOPS_SECRET_KEY must be set to a strong value (>=32 chars) outside development")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
