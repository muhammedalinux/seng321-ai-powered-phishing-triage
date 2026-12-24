"""Environment-backed settings for the API."""

from dataclasses import dataclass
from functools import lru_cache
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    app_env: str
    database_url: str
    jwt_secret_key: str
    jwt_algorithm: str
    access_token_expire_minutes: int
    cors_allowed_origins: list[str]
    risk_medium_threshold: int
    risk_critical_threshold: int


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    origins = os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173")
    secret = os.getenv("JWT_SECRET_KEY", "local-development-only-change-this-secret")
    app_env = os.getenv("APP_ENV", "development").lower()
    if app_env == "production" and (len(secret) < 32 or secret.startswith("local-development")):
        raise RuntimeError("JWT_SECRET_KEY must be a unique secret of at least 32 characters in production")
    medium = int(os.getenv("RISK_MEDIUM_THRESHOLD", "30"))
    critical = int(os.getenv("RISK_CRITICAL_THRESHOLD", "70"))
    if not 0 < medium < critical <= 100:
        raise RuntimeError("Risk thresholds must satisfy 0 < medium < critical <= 100")
    return Settings(
        app_env=app_env,
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql://phishing_user:change_me_password@localhost:5432/phishing_triage",
        ),
        jwt_secret_key=secret,
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        access_token_expire_minutes=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")),
        cors_allowed_origins=[item.strip() for item in origins.split(",") if item.strip()],
        risk_medium_threshold=medium,
        risk_critical_threshold=critical,
    )


def clear_settings_cache() -> None:
    """Clear cached settings, primarily for isolated tests."""
    get_settings.cache_clear()
