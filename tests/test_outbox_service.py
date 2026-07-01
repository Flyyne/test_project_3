import uuid
from unittest.mock import AsyncMock, MagicMock
import pytest
from utils.outbox.constants import PAYMENT_NEW_EVENT
from utils.services.outbox_service import OutboxService


@pytest.mark.asyncio
async def test_create_payment_event(mock_session: AsyncMock) -> None:
    payment_id = uuid.uuid4()
    service = OutboxService(mock_session, max_retries=3, lock_timeout_seconds=300)

    event = await service.create_payment_event(payment_id)

    mock_session.add.assert_called_once()
    mock_session.flush.assert_awaited_once()
    added_event = mock_session.add.call_args[0][0]
    assert added_event.event_type == PAYMENT_NEW_EVENT
    assert added_event.payload == {"payment_id": str(payment_id)}
    assert added_event.processed is False
    assert event.event_type == PAYMENT_NEW_EVENT


@pytest.mark.asyncio
async def test_claim_unprocessed(mock_session: AsyncMock) -> None:
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_session.execute = AsyncMock(return_value=mock_result)

    service = OutboxService(mock_session, max_retries=3, lock_timeout_seconds=300)
    events = await service.claim_unprocessed(limit=10)

    assert events == []
    mock_session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_mark_failed_increments_retry_and_marks_processed(
    mock_session: AsyncMock,
) -> None:
    event_id = uuid.uuid4()

    first_result = MagicMock()
    first_result.scalar_one.return_value = 3

    mock_session.execute = AsyncMock(return_value=first_result)

    service = OutboxService(mock_session, max_retries=3, lock_timeout_seconds=300)
    exceeded = await service.mark_failed(event_id, "ошибка публикации")

    assert exceeded is True
    assert mock_session.execute.await_count == 2
