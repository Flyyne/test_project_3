import uuid
from decimal import Decimal
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch
from utils.api.schemas import PaymentCreatedResponse
from utils.database.models import PaymentStatus


@pytest.mark.asyncio
async def test_create_payment_success(
    api_client: AsyncClient,
    mock_payment_service: AsyncMock,
) -> None:
    mock_response = PaymentCreatedResponse(
        payment_id=uuid.uuid4(), status=PaymentStatus.PENDING, created_at=uuid.uuid4()
    )

    with patch.object(
        mock_payment_service,
        "create_payment",
        new_callable=AsyncMock,
        return_value=mock_response,
    ):
        response = await api_client.post(
            "/v1/payments",
            json={
                "amount": "150.00",
                "currency": "RUB",
                "description": "Тест",
                "metadata": {},
                "webhook_url": "https://example.com/hook",
            },
            headers={"X-API-Key": "test-api-key", "Idempotency-Key": "unique-key-1"},
        )

    assert response.status_code == 202
    assert "payment_id" in response.json()
