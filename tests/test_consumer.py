import uuid
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from utils.config.settings import Settings
from utils.consumer.handler import PaymentMessage, process_payment_message
from utils.database.models import Currency, Payment, PaymentStatus
from utils.exceptions import NonRetryableError
from utils.gateway.payment_gateway import PaymentGatewayResult


@pytest.fixture
def consumer_settings() -> Settings:
    return Settings(
        api_key="test-key",
        database_url="postgresql+asyncpg://postgres:postgres@localhost:5432/payments_test",
        rabbitmq_url="amqp://guest:guest@localhost:5672/",
        payment_min_delay=0.01,
        payment_max_delay=0.02,
    )


@pytest.mark.asyncio
async def test_process_payment_message_payment_not_found(
    consumer_settings: Settings,
) -> None:
    message = PaymentMessage(payment_id=uuid.uuid4())
    mock_session = AsyncMock()

    with patch("utils.consumer.handler.get_async_session_factory") as mock_factory:
        mock_factory.return_value = MagicMock(return_value=mock_session)
        with patch(
            "utils.consumer.handler.PaymentService.mark_as_processing",
            new_callable=AsyncMock,
        ) as mock_mark:
            mock_mark.side_effect = NonRetryableError("не найден")
            await process_payment_message(message, settings=consumer_settings)
            mock_session.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_process_payment_message_skips_already_processed(
    consumer_settings: Settings,
) -> None:
    message = PaymentMessage(payment_id=uuid.uuid4())
    mock_session = AsyncMock()

    with patch("utils.consumer.handler.get_async_session_factory") as mock_factory:
        mock_factory.return_value = MagicMock(return_value=mock_session)
        with patch(
            "utils.consumer.handler.PaymentService.mark_as_processing",
            new_callable=AsyncMock,
        ) as mock_mark:
            from utils.exceptions import PaymentStatusConflictError

            mock_mark.side_effect = PaymentStatusConflictError("уже обработан")
            with patch("utils.consumer.handler.WebhookSender") as mock_sender_class:
                await process_payment_message(message, settings=consumer_settings)
                mock_sender_class.return_value.send.assert_not_called()


@pytest.mark.asyncio
async def test_process_payment_message_success(consumer_settings: Settings) -> None:
    payment = Payment(
        id=uuid.uuid4(),
        amount=Decimal("100.00"),
        currency=Currency.RUB,
        description="pending",
        metadata_={},
        status=PaymentStatus.PROCESSING,
        idempotency_key="key",
        webhook_url="https://example.com/hook",
        created_at=datetime.now(timezone.utc),
    )
    message = PaymentMessage(payment_id=payment.id)
    mock_session = AsyncMock()

    updated_payment = Payment(
        id=payment.id,
        amount=payment.amount,
        currency=payment.currency,
        description=payment.description,
        metadata_=payment.metadata_,
        status=PaymentStatus.SUCCEEDED,
        idempotency_key=payment.idempotency_key,
        webhook_url=payment.webhook_url,
        created_at=payment.created_at,
        processed_at=datetime.now(timezone.utc),
    )

    with patch("utils.consumer.handler.get_async_session_factory") as mock_factory:
        mock_factory.return_value = MagicMock(return_value=mock_session)
        with patch(
            "utils.consumer.handler.PaymentService.mark_as_processing",
            new_callable=AsyncMock,
            return_value=payment,
        ):
            with patch(
                "utils.consumer.handler.PaymentGateway.process_payment",
                new_callable=AsyncMock,
                return_value=PaymentGatewayResult(success=True, message="ok"),
            ):
                with patch(
                    "utils.consumer.handler.PaymentService.finalize_payment_status",
                    new_callable=AsyncMock,
                    return_value=updated_payment,
                ):
                    with patch(
                        "utils.consumer.handler.WebhookSender"
                    ) as mock_sender_class:
                        mock_sender_class.return_value.send = AsyncMock()
                        await process_payment_message(
                            message, settings=consumer_settings
                        )
                        mock_sender_class.return_value.send.assert_awaited_once()
