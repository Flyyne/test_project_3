import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, cast
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from utils.database.models import OutboxEvent
from utils.logging.logger import get_logger
from utils.outbox.constants import PAYMENT_NEW_EVENT
from utils.outbox.types import PaymentNewPayload

__all__ = ["OutboxService", "PAYMENT_NEW_EVENT"]

logger = get_logger(__name__)


class OutboxService:
    def __init__(
        self,
        session: AsyncSession,
        max_retries: int,
        lock_timeout_seconds: float,
    ) -> None:

        self._session = session
        self._max_retries = max_retries
        self._lock_timeout_seconds = lock_timeout_seconds

    async def create_payment_event(self, payment_id: uuid.UUID) -> OutboxEvent:
        payload: PaymentNewPayload = {"payment_id": str(payment_id)}
        event = OutboxEvent(
            event_type=PAYMENT_NEW_EVENT,
            payload=dict(payload),
            processed=False,
            retry_count=0,
        )
        self._session.add(event)
        await self._session.flush()
        logger.info("Создано outbox-событие %s для платежа %s", event.id, payment_id)
        return event

    async def claim_unprocessed(self, limit: int = 100) -> list[OutboxEvent]:
        lock_expired_before = datetime.now(timezone.utc) - timedelta(
            seconds=self._lock_timeout_seconds
        )
        result = await self._session.execute(
            select(OutboxEvent)
            .where(OutboxEvent.processed.is_(False))
            .where(OutboxEvent.retry_count < self._max_retries)
            .where(
                (OutboxEvent.locked_at.is_(None))
                | (OutboxEvent.locked_at < lock_expired_before)
            )
            .order_by(OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        events = list(result.scalars().all())
        if not events:
            return events

        now = datetime.now(timezone.utc)
        event_ids = [event.id for event in events]
        await self._session.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id.in_(event_ids))
            .values(locked_at=now)
        )
        for event in events:
            event.locked_at = now
        return events

    async def mark_processed(self, event_id: uuid.UUID) -> None:
        await self._session.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id == event_id)
            .values(
                processed=True,
                processed_at=datetime.now(timezone.utc),
                locked_at=None,
                error_message=None,
            )
        )
        logger.info("Outbox-событие %s помечено как обработанное", event_id)

    async def mark_failed(self, event_id: uuid.UUID, error_message: str) -> bool:
        result = await self._session.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id == event_id)
            .values(
                retry_count=OutboxEvent.retry_count + 1,
                error_message=error_message,
                locked_at=None,
            )
            .returning(OutboxEvent.retry_count)
        )
        new_retry_count = cast(int, result.scalar_one())
        exceeded = new_retry_count >= self._max_retries

        if exceeded:
            await self._session.execute(
                update(OutboxEvent)
                .where(OutboxEvent.id == event_id)
                .values(
                    processed=True,
                    processed_at=datetime.now(timezone.utc),
                )
            )
            logger.error(
                "Outbox-событие %s исчерпало %d попыток, помечено как failed",
                event_id,
                self._max_retries,
            )
        else:
            logger.warning(
                "Outbox-событие %s: ошибка публикации (попытка %d/%d): %s",
                event_id,
                new_retry_count,
                self._max_retries,
                error_message,
            )
        return exceeded

    async def get_failed_event_payload(self, event_id: uuid.UUID) -> dict[str, Any]:
        result = await self._session.execute(
            select(OutboxEvent).where(OutboxEvent.id == event_id)
        )
        event = result.scalar_one()
        return {
            "event_id": str(event.id),
            "event_type": event.event_type,
            "payload": event.payload,
            "retry_count": event.retry_count,
            "error_message": event.error_message,
        }

    async def bulk_mark_processed(self, event_ids: list[uuid.UUID]) -> None:
        from sqlalchemy import update
        from datetime import datetime, timezone

        await self._session.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id.in_(event_ids))
            .values(
                processed=True,
                processed_at=datetime.now(timezone.utc),
                locked_at=None,
                error_message=None,
            )
        )
        logger.info(
            "Пакет outbox-событий (%d шт.) помечен как обработанный", len(event_ids)
        )
