import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, Field, HttpUrl, field_validator
from utils.database.models import Currency, Payment, PaymentStatus

METADATA_MAX_KEYS = 50
METADATA_KEY_MAX_LENGTH = 128


class CreatePaymentRequest(BaseModel):
    amount: Decimal = Field(gt=0, decimal_places=2)
    currency: Currency
    description: str = Field(min_length=1, max_length=512)
    metadata: dict[str, Any] = Field(default_factory=dict)
    webhook_url: HttpUrl

    @field_validator("metadata")
    @classmethod
    def validate_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > METADATA_MAX_KEYS:
            raise ValueError(
                f"metadata не может содержать более {METADATA_MAX_KEYS} ключей"
            )
        for key in value:
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Ключи metadata должны быть непустыми строками")
            if len(key) > METADATA_KEY_MAX_LENGTH:
                raise ValueError(
                    f"Ключ metadata не может быть длиннее {METADATA_KEY_MAX_LENGTH} символов"
                )
        return value


class PaymentCreatedResponse(BaseModel):
    payment_id: uuid.UUID
    status: PaymentStatus
    created_at: datetime

    model_config = {"from_attributes": True}


class PaymentDetailResponse(BaseModel):
    payment_id: uuid.UUID
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    status: PaymentStatus
    idempotency_key: str
    webhook_url: str
    created_at: datetime
    processed_at: datetime | None

    @classmethod
    def from_payment(cls, payment: Payment) -> "PaymentDetailResponse":
        return cls(
            payment_id=payment.id,
            amount=payment.amount,
            currency=payment.currency,
            description=payment.description,
            metadata=payment.metadata_ if payment.metadata_ is not None else {},
            status=payment.status,
            idempotency_key=payment.idempotency_key,
            webhook_url=payment.webhook_url,
            created_at=payment.created_at,
            processed_at=payment.processed_at,
        )
