from __future__ import annotations

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DineFlow API"
    environment: str = "development"
    secret_key: str = "development-only-change-this-secret-before-deploying-123456789"
    access_token_minutes: int = Field(default=45, ge=5, le=120)
    database_url: str = "sqlite:///./dineflow.db"
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    otp_expiry_minutes: int = Field(default=5, ge=2, le=10)
    demo_otp_enabled: bool = True
    auto_create_schema: bool = True
    seed_demo_data: bool = True
    docs_enabled: bool = True
    allowed_hosts: str = "localhost,127.0.0.1"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def env_name(self) -> str:
        return self.environment.strip().lower()

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.frontend_origins.split(",") if origin.strip()]

    @property
    def trusted_hosts(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.env_name == "production":
            if len(self.secret_key) < 48 or self.secret_key.startswith("development-only"):
                raise ValueError("Production requires a unique SECRET_KEY of at least 48 characters")
            if self.demo_otp_enabled:
                raise ValueError("DEMO_OTP_ENABLED must be false in production")
            if self.auto_create_schema or self.seed_demo_data:
                raise ValueError("Disable AUTO_CREATE_SCHEMA and SEED_DEMO_DATA in production; use migrations")
            if not self.cors_origins or "*" in self.cors_origins:
                raise ValueError("Production CORS must contain explicit trusted frontend origins")
            if not self.trusted_hosts or "*" in self.trusted_hosts:
                raise ValueError("Production ALLOWED_HOSTS must contain explicit trusted hostnames")
        return self


settings = Settings()
