import uuid
from datetime import datetime, timezone
from decimal import Decimal
import pytest
from utils.database.models import PaymentStatus
from utils.webhook.sender import WebhookPayload


@pytest.mark.parametrize(
    "amount,currency,status",
    [
        (Decimal("100.00"), "RUB", PaymentStatus.SUCCEEDED),
        (Decimal("50.50"), "USD", PaymentStatus.FAILED),
    ],
)
def test_webhook_payload_to_dict(
    amount: Decimal, currency: str, status: PaymentStatus
) -> None:
    processed_at = datetime(2026, 6, 22, 12, 0, 0, tzinfo=timezone.utc)
    payment_id = uuid.uuid4()

    payload = WebhookPayload(
        payment_id=payment_id,
        status=status,
        amount=amount,
        currency=currency,
        processed_at=processed_at,
    )
    data = payload.to_dict()

    assert data["payment_id"] == str(payment_id)
    assert data["status"] == status.value
    assert data["amount"] == str(amount)
    assert data["currency"] == currency
    assert data["processed_at"] == processed_at.isoformat()
