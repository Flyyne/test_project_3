import uuid
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from utils.api.schemas import CreatePaymentRequest
from utils.config.settings import Settings
from utils.database.models import Currency, Payment, PaymentStatus
from utils.exceptions import PaymentNotFoundError, PaymentStatusConflictError
from utils.services.payment_service import PaymentService


@pytest.mark.asyncio
async def test_create_payment_persists_without_commit(
    mock_session: AsyncMock, test_settings: Settings
) -> None:
    service = PaymentService(mock_session, settings=test_settings)
    request = CreatePaymentRequest(
        amount=Decimal("100.00"),
        currency=Currency.RUB,
        description="Тест",
        metadata={},
        webhook_url="https://example.com/hook",
    )

    with patch.object(
        service._outbox_service, "create_payment_event", new_callable=AsyncMock
    ):

        async def mock_flush() -> None:
            for call in mock_session.add.call_args_list:
                payment_obj = call[0][0]
                if payment_obj.id is None:
                    payment_obj.id = uuid.uuid4()
                payment_obj.created_at = datetime.now(timezone.utc)

        mock_session.flush = AsyncMock(side_effect=mock_flush)
        result = await service.create_payment(request, "key-new")

    assert result.status == PaymentStatus.PENDING
    mock_session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_get_payment_not_found(
    mock_session: AsyncMock, test_settings: Settings
) -> None:
    service = PaymentService(mock_session, settings=test_settings)

    with patch.object(service, "_get_by_id", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = None
        with pytest.raises(PaymentNotFoundError, match="не найден"):
            await service.get_payment(uuid.uuid4())


@pytest.mark.asyncio
async def test_finalize_payment_status_conflict(
    mock_session: AsyncMock,
    sample_payment: Payment,
    test_settings: Settings,
) -> None:
    sample_payment.status = PaymentStatus.SUCCEEDED
    service = PaymentService(mock_session, settings=test_settings)

    with patch.object(
        service, "_get_payment_for_update", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = sample_payment
        with pytest.raises(PaymentStatusConflictError):
            await service.finalize_payment_status(
                sample_payment.id,
                PaymentStatus.FAILED,
                datetime.now(timezone.utc),
            )


@pytest.mark.asyncio
async def test_wait_for_created_response_retries(
    mock_session: AsyncMock,
    sample_payment: Payment,
    test_settings: Settings,
) -> None:
    service = PaymentService(mock_session, settings=test_settings)

    with patch.object(
        service, "get_by_idempotency_key", new_callable=AsyncMock
    ) as mock_get:
        mock_get.side_effect = [None, sample_payment]
        with patch(
            "utils.services.payment_service.asyncio.sleep", new_callable=AsyncMock
        ):
            result = await service.wait_for_created_response_by_idempotency_key(
                "race-key",
                max_attempts=2,
                base_delay=0.01,
            )

    assert result.payment_id == sample_payment.id


@pytest.mark.asyncio
async def test_mark_as_processing_sets_status(
    mock_session: AsyncMock,
    sample_payment: Payment,
    test_settings: Settings,
) -> None:
    service = PaymentService(mock_session, settings=test_settings)

    with patch.object(
        service, "_get_payment_for_update", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = sample_payment
        payment = await service.mark_as_processing(sample_payment.id)

    assert payment.status == PaymentStatus.PROCESSING
