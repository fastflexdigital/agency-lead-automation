from typing import Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET_KEY = "dev-only-change-me-please-use-a-real-secret"
ALLOWED_ENVIRONMENTS = {"development", "test", "staging", "production"}
ALLOWED_AI_PROVIDERS = {"gemini", "openai"}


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

    jwt_secret_key: str = DEFAULT_JWT_SECRET_KEY
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    n8n_webhook_url: Optional[str] = None
    n8n_webhook_timeout_seconds: float = 10.0
    n8n_callback_secret: Optional[str] = None
    n8n_callback_tolerance_seconds: int = 300
    n8n_callback_max_body_bytes: int = 65536
    public_base_url: Optional[str] = None

    dispatch_enabled: bool = True
    dispatch_interval_seconds: float = 30.0
    dispatch_batch_size: int = 20
    follow_up_max_attempts: int = 3
    follow_up_max_delivery_generations: int = 3
    follow_up_retry_base_seconds: int = 60
    follow_up_retry_max_seconds: int = 3600
    follow_up_processing_timeout_minutes: int = 30
    delivery_max_attempts: int = 3
    delivery_retry_base_seconds: int = 60
    delivery_retry_max_seconds: int = 3600
    delivery_processing_timeout_seconds: int = 300
    auto_follow_up_delay_hours: int = 0

    ai_enabled: bool = False
    gemini_enabled: bool = False
    ai_provider: str = "gemini"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_api_base_url: str = (
        "https://generativelanguage.googleapis.com/v1beta"
    )
    gemini_timeout_seconds: float = 15.0
    gemini_max_output_tokens: int = 256
    gemini_generation_lock_seconds: int = 30

    openai_api_key: Optional[str] = None
    openai_model: str = "minimaxai/minimax-m3.1-flash"
    openai_api_base_url: str = "https://integrate.api.nvidia.com/v1"
    openai_timeout_seconds: float = 120.0
    openai_max_output_tokens: int = 256
    openai_json_mode: bool = True

    @field_validator("ai_provider")
    @classmethod
    def normalize_ai_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in ALLOWED_AI_PROVIDERS:
            allowed = ", ".join(sorted(ALLOWED_AI_PROVIDERS))
            raise ValueError(f"AI_PROVIDER must be one of: {allowed}")
        return normalized

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in ALLOWED_ENVIRONMENTS:
            allowed = ", ".join(sorted(ALLOWED_ENVIRONMENTS))
            raise ValueError(f"ENVIRONMENT must be one of: {allowed}")
        return normalized

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        normalized = value.strip()
        if normalized.startswith("postgres://"):
            return "postgresql+psycopg://" + normalized[len("postgres://") :]
        if normalized.startswith("postgresql://"):
            return "postgresql+psycopg://" + normalized[len("postgresql://") :]
        return normalized

    @model_validator(mode="after")
    def validate_deployment_settings(self) -> "Settings":
        if self.ai_enabled or self.gemini_enabled:
            if self.ai_provider == "openai":
                if not (self.openai_api_key or "").strip():
                    raise ValueError(
                        "OPENAI_API_KEY is required when AI_PROVIDER=openai "
                        "and AI is enabled"
                    )
            elif not (self.gemini_api_key or "").strip():
                raise ValueError(
                    "GEMINI_API_KEY is required when GEMINI_ENABLED=true"
                )

        if self.environment == "production":
            if not self.database_url:
                raise ValueError("DATABASE_URL is required in production")
            if self.database_url.lower().startswith("sqlite"):
                raise ValueError(
                    "SQLite is not supported in production; use PostgreSQL"
                )
            if (
                self.jwt_secret_key == DEFAULT_JWT_SECRET_KEY
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be a non-default value of at least "
                    "32 characters in production"
                )
            if not self.cors_origin_list:
                raise ValueError(
                    "CORS_ORIGINS must contain at least one origin in production"
                )
            if "*" in self.cors_origin_list:
                raise ValueError(
                    "Wildcard CORS origins are not allowed in production"
                )

        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def ai_is_enabled(self) -> bool:
        return self.ai_enabled or self.gemini_enabled

    @property
    def ai_api_key(self) -> Optional[str]:
        if self.ai_provider == "openai":
            return self.openai_api_key
        return self.gemini_api_key

    @property
    def ai_model(self) -> str:
        if self.ai_provider == "openai":
            return self.openai_model
        return self.gemini_model

    @property
    def ai_timeout_seconds(self) -> float:
        if self.ai_provider == "openai":
            return self.openai_timeout_seconds
        return self.gemini_timeout_seconds

    @property
    def ai_max_output_tokens(self) -> int:
        if self.ai_provider == "openai":
            return self.openai_max_output_tokens
        return self.gemini_max_output_tokens


settings = Settings()
