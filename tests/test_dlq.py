import uuid
from unittest.mock import AsyncMock, patch
import pytest
from utils.config.settings import Settings
from utils.consumer.app import handle_dead_letter_message, handle_payment_message
from utils.consumer.handler import PaymentMessage
from utils.exceptions import NonRetryableError


@pytest.fixture
def consumer_settings() -> Settings:
    return Settings(
        api_key="test-key",
        database_url="postgresql+asyncpg://postgres:postgres@localhost:5432/payments_test",
        rabbitmq_url="amqp://guest:guest@localhost:5672/",
        consumer_max_retries=3,
    )


@pytest.mark.asyncio
async def test_handle_payment_message_non_retryable(
    consumer_settings: Settings,
) -> None:
    message = PaymentMessage(payment_id=uuid.uuid4())

    with patch(
        "utils.consumer.app.process_payment_message",
        new_callable=AsyncMock,
        side_effect=NonRetryableError("не найден"),
    ):
        await handle_payment_message(message, consumer_settings)


@pytest.mark.asyncio
async def test_handle_dead_letter_message(consumer_settings: Settings) -> None:
    message = PaymentMessage(payment_id=uuid.uuid4())
    await handle_dead_letter_message(message, consumer_settings)
