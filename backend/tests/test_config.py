import pytest
from pydantic import ValidationError

from app.config import DEFAULT_JWT_SECRET_KEY, Settings


def make_settings(**overrides):
    values = {
        "environment": "production",
        "database_url": "postgresql+psycopg://user:password@db:5432/fastflex",
        "jwt_secret_key": "a" * 32,
        "cors_origins": "https://leads.example.com",
        "gemini_enabled": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_development_defaults_are_allowed() -> None:
    settings = Settings(
        _env_file=None,
        environment="development",
        jwt_secret_key=DEFAULT_JWT_SECRET_KEY,
    )

    assert settings.environment == "development"
    assert settings.jwt_secret_key == DEFAULT_JWT_SECRET_KEY


def test_environment_is_normalized() -> None:
    settings = make_settings(environment="PRODUCTION")

    assert settings.environment == "production"


@pytest.mark.parametrize(
    "database_url",
    [
        "postgres://user:password@db:5432/fastflex",
        "postgresql://user:password@db:5432/fastflex",
    ],
)
def test_postgres_database_url_uses_psycopg_driver(database_url: str) -> None:
    settings = make_settings(database_url=database_url)

    assert settings.database_url == (
        "postgresql+psycopg://user:password@db:5432/fastflex"
    )


def test_unknown_environment_is_rejected() -> None:
    with pytest.raises(ValidationError, match="ENVIRONMENT"):
        make_settings(environment="preview")


def test_production_requires_database_url() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        make_settings(database_url=None)


def test_production_rejects_sqlite() -> None:
    with pytest.raises(ValidationError, match="SQLite"):
        make_settings(database_url="sqlite:///./fastflex.db")


def test_production_rejects_default_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(jwt_secret_key=DEFAULT_JWT_SECRET_KEY)


def test_production_rejects_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(jwt_secret_key="too-short")


def test_production_requires_cors_origins() -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        make_settings(cors_origins="  ")


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        make_settings(cors_origins="*")


def test_gemini_requires_api_key_when_enabled() -> None:
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        make_settings(gemini_enabled=True, gemini_api_key=None)


def test_openai_requires_api_key_when_enabled() -> None:
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        make_settings(
            gemini_enabled=True,
            ai_provider="openai",
            openai_api_key=None,
        )


def test_openai_provider_accepts_key_when_enabled() -> None:
    settings = make_settings(
        gemini_enabled=True,
        ai_provider="OPENAI",
        openai_api_key="nvapi-test",
        openai_model="minimaxai/minimax-m3.1-flash",
    )

    assert settings.ai_provider == "openai"
    assert settings.ai_api_key == "nvapi-test"
    assert settings.ai_model == "minimaxai/minimax-m3.1-flash"


def test_gemini_provider_resolves_ai_helpers() -> None:
    settings = make_settings(
        gemini_enabled=True,
        gemini_api_key="gem-key",
        gemini_model="gemini-test",
        gemini_timeout_seconds=9.0,
        gemini_max_output_tokens=111,
    )

    assert settings.ai_api_key == "gem-key"
    assert settings.ai_model == "gemini-test"
    assert settings.ai_timeout_seconds == 9.0
    assert settings.ai_max_output_tokens == 111


def test_unknown_ai_provider_is_rejected() -> None:
    with pytest.raises(ValidationError, match="AI_PROVIDER"):
        make_settings(ai_provider="anthropic")


def test_valid_production_settings_are_accepted() -> None:
    settings = make_settings()

    assert settings.environment == "production"
    assert settings.cors_origin_list == ["https://leads.example.com"]
