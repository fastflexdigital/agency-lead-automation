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


settings = Settings()
