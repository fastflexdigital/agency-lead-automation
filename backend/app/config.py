from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FastFlex LeadFlow"
    environment: str = "development"
    database_url: Optional[str] = None

    default_phone_region: str = "US"
    duplicate_window_days: int = 14

    jwt_secret_key: str = "dev-only-change-me-please-use-a-real-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    n8n_webhook_url: Optional[str] = None
    n8n_webhook_timeout_seconds: float = 10.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
