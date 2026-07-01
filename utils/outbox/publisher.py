import asyncio
import uuid
from typing import Any, cast
from faststream.rabbit import RabbitBroker
from utils.config.settings import Settings
from utils.database.session import get_async_session_factory
from utils.logging.logger import get_logger
from utils.outbox.constants import PAYMENT_NEW_EVENT
from utils.outbox.types import PaymentNewPayload
from utils.services.outbox_service import OutboxService

logger = get_logger(__name__)


class OutboxPublisher:
    def __init__(self, settings: Settings, broker: RabbitBroker) -> None:
        self._settings = settings
        self._broker = broker
        self._running = False

    async def start(self) -> None:
        self._running = True
        logger.info("Запущен outbox publisher")
        while self._running:
            try:
                await self._process_batch()
            except Exception as error:
                logger.error(
                    "Ошибка в цикле outbox publisher: %s", error, exc_info=True
                )
            await asyncio.sleep(self._settings.outbox_poll_interval)

    async def stop(self) -> None:
        self._running = False
        logger.info("Outbox publisher остановлен")

    async def _process_batch(self) -> None:
        factory = get_async_session_factory()
        claimed_events: list[tuple[uuid.UUID, str, dict[str, Any]]] = []

        async with factory() as session:
            outbox_service = OutboxService(
                session,
                max_retries=self._settings.outbox_max_retries,
                lock_timeout_seconds=self._settings.outbox_lock_timeout_seconds,
            )
            events = await outbox_service.claim_unprocessed()
            claimed_events = [
                (event.id, event.event_type, dict(event.payload)) for event in events
            ]
            await session.commit()

        if not claimed_events:
            return

        success_ids: list[uuid.UUID] = []
        failed_events: list[tuple[uuid.UUID, str]] = []

        for event_id, event_type, payload in claimed_events:
            try:
                await self._publish_event(event_type, payload)
                success_ids.append(event_id)
            except Exception as error:
                logger.warning(
                    "Ошибка публикации outbox-события %s: %s", event_id, error
                )

                if (
                        isinstance(error, (OSError, RuntimeError))
                        or "broker" in str(error).lower()
                ):
                    logger.error(
                        "Критическая ошибка сети брокера. Прерываем обработку пакета."
                    )
                    failed_events.append((event_id, str(error)))
                    break

                failed_events.append((event_id, str(error)))

        should_send_to_dlq_payloads: list[dict[str, Any]] = []

        async with factory() as session:
            outbox_service = OutboxService(
                session,
                max_retries=self._settings.outbox_max_retries,
                lock_timeout_seconds=self._settings.outbox_lock_timeout_seconds,
            )

            if success_ids:
                await outbox_service.bulk_mark_processed(success_ids)

            for event_id, err_msg in failed_events:
                exceeded = await outbox_service.mark_failed(event_id, err_msg)
                if exceeded:
                    dlq_payload = await outbox_service.get_failed_event_payload(
                        event_id
                    )
                    should_send_to_dlq_payloads.append(dlq_payload)

            await session.commit()

        for dlq_payload in should_send_to_dlq_payloads:
            try:
                await self._broker.publish(dlq_payload, queue=self._settings.outbox_dlq)
            except Exception as dlq_error:
                logger.error("Не удалось отправить outbox-событие в DLQ: %s", dlq_error)

    async def _publish_event(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == PAYMENT_NEW_EVENT:
            typed_payload = cast(PaymentNewPayload, payload)
            payment_id = uuid.UUID(typed_payload["payment_id"])
            await self._broker.publish(
                {"payment_id": str(payment_id)},
                queue=self._settings.payments_queue,
            )
            logger.info(
                "Опубликовано событие %s для платежа %s",
                self._settings.payments_queue,
                payment_id,
            )
            return

        raise ValueError(f"Неизвестный тип события: {event_type}")
