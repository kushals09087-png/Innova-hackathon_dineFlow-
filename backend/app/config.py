from __future__ import annotations

import os
import re

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_OVERLY_PERMISSIVE_ORIGIN_PATTERNS = {
    ".*",
    "^.*$",
    ".+",
    "^.+$",
    "https?://.*",
    "^https?://.*$",
    "https://.*",
    "^https://.*$",
}


def _vercel_runtime_hosts() -> list[str]:
    if not os.getenv("VERCEL"):
        return []
    hosts: list[str] = []
    for var in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
        raw = os.getenv(var, "").strip()
        if not raw:
            continue
        cleaned = raw.removeprefix("https://").removeprefix("http://").split("/")[0].strip()
        if cleaned and cleaned not in hosts:
            hosts.append(cleaned)
    return hosts


def normalize_database_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs to SQLAlchemy's `postgresql+psycopg://` driver dialect."""
    cleaned = (raw_url or "").strip()
    if cleaned.startswith("postgres://"):
        return f"postgresql+psycopg://{cleaned.removeprefix('postgres://')}"
    if cleaned.startswith("postgresql://"):
        return f"postgresql+psycopg://{cleaned.removeprefix('postgresql://')}"
    return cleaned


class Settings(BaseSettings):
    app_name: str = "DineFlow API"
    environment: str = "development"
    secret_key: str = "development-only-change-this-secret-before-deploying-123456789"
    access_token_minutes: int = Field(default=45, ge=5, le=120)
    database_url: str = "sqlite:///./dineflow.db"
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_origin_regex: str = ""
    otp_expiry_minutes: int = Field(default=5, ge=2, le=10)
    demo_otp_enabled: bool = True
    demo_showcase_enabled: bool = False
    demo_showcase_otp: str = "246810"
    auto_create_schema: bool = True
    seed_demo_data: bool = True
    bootstrap_if_empty: bool = False
    docs_enabled: bool = True
    allowed_hosts: str = "localhost,127.0.0.1"

    # Voice & multilingual speech provider adapters (credentials remain backend-only)
    speech_stt_provider: str = "browser_fallback"  # none | browser_fallback | sarvam
    speech_tts_provider: str = "edge_neural"  # none | browser_fallback | edge_neural | sarvam
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    voice_cache_dir: str = "data/voice_cache"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def _clean_database_url(cls, value: str) -> str:
        return normalize_database_url(str(value or ""))

    @property
    def env_name(self) -> str:
        return self.environment.strip().lower()

    @property
    def cors_origins(self) -> list[str]:
        origins = [origin.strip().rstrip("/") for origin in self.frontend_origins.split(",") if origin.strip()]
        if "*" not in origins:
            for host in _vercel_runtime_hosts():
                origin = f"https://{host}"
                if origin not in origins:
                    origins.append(origin)
        return origins

    @property
    def cors_origin_regex(self) -> str | None:
        raw = self.frontend_origin_regex.strip()
        return raw or None

    @property
    def trusted_hosts(self) -> list[str]:
        hosts = [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]
        if "*" not in hosts:
            for host in _vercel_runtime_hosts():
                if host not in hosts:
                    hosts.append(host)
        return hosts

    def is_allowed_origin(self, origin: str | None) -> bool:
        if not origin:
            return True
        cleaned = origin.strip().rstrip("/")
        if "*" in self.cors_origins:
            return True
        if cleaned in self.cors_origins:
            return True
        pattern = self.cors_origin_regex
        if pattern:
            try:
                return bool(re.fullmatch(pattern, cleaned))
            except re.error:
                return False
        return False

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.database_url == "sqlite:///./dineflow.db" and not os.getenv("PYTEST_CURRENT_TEST"):
            priority_keys = (
                "DINEFLOW_DATABASE_URL",
                "DINEFLOW_POSTGRES_URL",
                "DINEFLOW_DATABASE_URL_UNPOOLED",
                "DINEFLOW_POSTGRES_PRISMA_URL",
                "POSTGRES_URL",
                "STORAGE_POSTGRES_URL",
                "POSTGRES_PRISMA_URL",
                "DATABASE_URL_UNPOOLED",
            )
            chosen = ""
            for env_key in priority_keys:
                candidate = (os.getenv(env_key) or "").strip()
                if candidate.startswith(("postgres://", "postgresql://")):
                    chosen = candidate
                    break
            if not chosen:
                for env_key in sorted(os.environ):
                    if env_key.endswith(("_DATABASE_URL", "_POSTGRES_URL")):
                        candidate = (os.getenv(env_key) or "").strip()
                        if candidate.startswith(("postgres://", "postgresql://")):
                            chosen = candidate
                            break
            if chosen:
                self.database_url = normalize_database_url(chosen)

        if self.demo_showcase_enabled and (len(self.demo_showcase_otp) != 6 or not self.demo_showcase_otp.isdigit()):
            raise ValueError("DEMO_SHOWCASE_OTP must be a 6-digit numeric code")

        if self.cors_origin_regex:
            if self.cors_origin_regex in _OVERLY_PERMISSIVE_ORIGIN_PATTERNS:
                raise ValueError("FRONTEND_ORIGIN_REGEX must pin an approved domain, not a wildcard catch-all")
            try:
                re.compile(self.cors_origin_regex)
            except re.error as exc:
                raise ValueError(f"FRONTEND_ORIGIN_REGEX is invalid regular expression: {exc}") from exc

        if self.env_name not in {"development", "dev", "local", "test", "testing"}:
            if len(self.secret_key) < 48 or self.secret_key.startswith("development-only"):
                raise ValueError("Non-development environments require a unique SECRET_KEY of at least 48 characters")
            if self.demo_otp_enabled:
                raise ValueError("DEMO_OTP_ENABLED must be false outside development/test")
            if self.auto_create_schema or self.seed_demo_data:
                raise ValueError("Disable AUTO_CREATE_SCHEMA and SEED_DEMO_DATA outside development/test; use migrations")
            if not self.cors_origins or "*" in self.cors_origins:
                raise ValueError("Non-development CORS must contain explicit trusted frontend origins")
            if not self.trusted_hosts or "*" in self.trusted_hosts:
                raise ValueError("Non-development ALLOWED_HOSTS must contain explicit trusted hostnames")
        return self


settings = Settings()
