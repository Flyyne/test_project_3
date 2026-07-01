import os
import pytest
from pydantic import ValidationError
from utils.config.settings import Settings, get_settings


def test_settings_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://localhost/db")
    monkeypatch.setenv("RABBITMQ_URL", "amqp://localhost")
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        Settings()


def test_settings_validates_success_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", "key")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://localhost/db")
    monkeypatch.setenv("RABBITMQ_URL", "amqp://localhost")
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        Settings(payment_success_rate=1.5)


def test_settings_validates_payment_delay_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_KEY", "key")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://localhost/db")
    monkeypatch.setenv("RABBITMQ_URL", "amqp://localhost")
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        Settings(payment_min_delay=5.0, payment_max_delay=2.0)
