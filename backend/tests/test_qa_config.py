"""QA unit tests for environment-based settings (#52)."""

import pytest

from app.core.config import clear_settings_cache, get_settings

SETTING_NAMES = [
    "APP_ENV",
    "JWT_SECRET_KEY",
    "CORS_ALLOWED_ORIGINS",
    "RISK_MEDIUM_THRESHOLD",
    "RISK_CRITICAL_THRESHOLD",
    "ACCESS_TOKEN_EXPIRE_MINUTES",
]


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch):
    for name in SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_defaults_match_the_srs():
    settings = get_settings()
    assert settings.app_env == "development"
    assert settings.access_token_expire_minutes == 60
    assert settings.risk_medium_threshold == 30
    assert settings.risk_critical_threshold == 70
    assert "http://localhost:5173" in settings.cors_allowed_origins


def test_cors_origins_are_trimmed_and_empty_items_ignored(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", " http://a.example.test , ,http://b.example.test ")
    assert get_settings().cors_allowed_origins == ["http://a.example.test", "http://b.example.test"]


@pytest.mark.parametrize("secret", ["too-short", "local-development-only-change-this-secret"])
def test_production_rejects_weak_or_default_secret(monkeypatch, secret):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", secret)
    with pytest.raises(RuntimeError):
        get_settings()


def test_production_accepts_a_long_unique_secret(monkeypatch):
    monkeypatch.setenv("APP_ENV", "Production")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 40)
    assert get_settings().app_env == "production"


@pytest.mark.parametrize(("medium", "critical"), [("70", "30"), ("0", "70"), ("30", "101")])
def test_invalid_risk_thresholds_are_rejected(monkeypatch, medium, critical):
    monkeypatch.setenv("RISK_MEDIUM_THRESHOLD", medium)
    monkeypatch.setenv("RISK_CRITICAL_THRESHOLD", critical)
    with pytest.raises(RuntimeError):
        get_settings()


def test_settings_are_cached_until_cleared(monkeypatch):
    first = get_settings()
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
    assert get_settings() is first
    clear_settings_cache()
    assert get_settings().access_token_expire_minutes == 15
