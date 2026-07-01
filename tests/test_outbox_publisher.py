import uuid
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from utils.config.settings import Settings
from utils.outbox.constants import PAYMENT_NEW_EVENT
from utils.outbox.publisher import OutboxPublisher


@pytest.fixture
def publisher_settings() -> Settings:
    return Settings(
        api_key="test-key",
        database_url="postgresql+asyncpg://postgres:postgres@localhost:5432/payments_test",
        rabbitmq_url="amqp://guest:guest@localhost:5672/",
        outbox_max_retries=3,
        outbox_base_delay=0.01,
    )


@pytest.mark.asyncio
async def test_process_batch_publishes_and_marks_processed_bulk(
    publisher_settings: Settings,
) -> None:
    broker = AsyncMock()
    publisher = OutboxPublisher(publisher_settings, broker)

    mock_event = MagicMock()
    mock_event.id = uuid.uuid4()
    mock_event.event_type = PAYMENT_NEW_EVENT
    mock_event.payload = {"payment_id": str(uuid.uuid4())}

    mock_outbox = AsyncMock()
    mock_outbox.claim_unprocessed = AsyncMock(return_value=[mock_event])

    mock_session = AsyncMock()
    mock_factory = MagicMock(return_value=mock_session)

    with patch(
        "utils.outbox.publisher.get_async_session_factory", return_value=mock_factory
    ):
        with patch("utils.outbox.publisher.OutboxService", return_value=mock_outbox):
            await publisher._process_batch()

    broker.publish.assert_awaited_once()
    mock_outbox.bulk_mark_processed.assert_awaited_once_with([mock_event.id])


@pytest.mark.asyncio
async def test_process_batch_handles_broker_failure(
    publisher_settings: Settings,
) -> None:
    broker = AsyncMock()
    broker.publish = AsyncMock(side_effect=RuntimeError("broker down"))
    publisher = OutboxPublisher(publisher_settings, broker)

    mock_event = MagicMock()
    mock_event.id = uuid.uuid4()
    mock_event.event_type = PAYMENT_NEW_EVENT
    mock_event.payload = {"payment_id": str(uuid.uuid4())}

    mock_outbox = AsyncMock()
    mock_outbox.claim_unprocessed = AsyncMock(return_value=[mock_event])
    mock_outbox.mark_failed = AsyncMock(return_value=True)
    mock_outbox.get_failed_event_payload = AsyncMock(
        return_value={"event_id": str(mock_event.id)}
    )

    mock_session = AsyncMock()
    mock_factory = MagicMock(return_value=mock_session)

    with patch(
        "utils.outbox.publisher.get_async_session_factory", return_value=mock_factory
    ):
        with patch("utils.outbox.publisher.OutboxService", return_value=mock_outbox):
            await publisher._process_batch()

    mock_outbox.mark_failed.assert_awaited_once_with(mock_event.id, "broker down")
