from functools import lru_cache
from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    api_key: str = Field(min_length=1)
    database_url: str = Field(min_length=1)
    rabbitmq_url: str = Field(min_length=1)

    payments_queue: str = "payments.new"
    payments_dlq: str = "payments.new.dlq"
    outbox_dlq: str = "outbox.dlq"

    outbox_poll_interval: float = Field(default=1.0, gt=0)
    outbox_max_retries: int = Field(default=3, ge=1)
    outbox_base_delay: float = Field(default=1.0, gt=0)
    outbox_lock_timeout_seconds: float = Field(default=300.0, gt=0)

    webhook_max_retries: int = Field(default=3, ge=1)
    webhook_base_delay: float = Field(default=1.0, gt=0)
    webhook_total_timeout: float = Field(default=30.0, gt=0)

    payment_success_rate: float = Field(default=0.9, ge=0.0, le=1.0)
    payment_min_delay: float = Field(default=2.0, gt=0)
    payment_max_delay: float = Field(default=5.0, gt=0)
    consumer_max_retries: int = Field(default=3, ge=1)
    consumer_base_delay: float = Field(default=1.0, gt=0)

    idempotency_key_max_length: int = Field(default=255, ge=1, le=512)

    @field_validator("payment_max_delay")
    @classmethod
    def validate_payment_max_delay(cls, value: float, info: ValidationInfo) -> float:
        min_delay = info.data.get("payment_min_delay")
        if min_delay is not None and value < min_delay:
            raise ValueError("payment_max_delay должен быть >= payment_min_delay")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
