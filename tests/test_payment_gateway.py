import uuid
from unittest.mock import AsyncMock, patch
import pytest
from utils.config.settings import Settings
from utils.gateway.payment_gateway import PaymentGateway


@pytest.mark.parametrize(
    "random_value,expected_success",
    [
        (0.05, True),
        (0.95, False),
    ],
)
@pytest.mark.asyncio
async def test_payment_gateway_result(
    random_value: float,
    expected_success: bool,
) -> None:
    settings = Settings(
        api_key="test-key",
        database_url="sqlite+aiosqlite:///:memory:",
        rabbitmq_url="amqp://guest:guest@localhost:5672/",
        payment_success_rate=0.9,
        payment_min_delay=0.01,
        payment_max_delay=0.02,
    )
    gateway = PaymentGateway(settings)

    with patch(
        "utils.gateway.payment_gateway.random.random", return_value=random_value
    ):
        with patch(
            "utils.gateway.payment_gateway.asyncio.sleep", new_callable=AsyncMock
        ):
            result = await gateway.process_payment(uuid.uuid4())

    assert result.success is expected_success
