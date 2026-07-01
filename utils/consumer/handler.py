import uuid
from datetime import datetime, timezone
from pydantic import BaseModel
from utils.config.settings import Settings, get_settings
from utils.database.session import get_async_session_factory
from utils.exceptions import (
    NonRetryableError,
    PaymentNotFoundError,
    PaymentStatusConflictError,
)
from utils.gateway.payment_gateway import PaymentGateway
from utils.logging.logger import get_logger
from utils.services.payment_service import PaymentService
from utils.webhook.sender import WebhookPayload, WebhookSender

logger = get_logger(__name__)


class PaymentMessage(BaseModel):
    payment_id: uuid.UUID


async def process_payment_message(
        message: PaymentMessage,
        settings: Settings | None = None,
) -> None:
    config = settings or get_settings()
    gateway = PaymentGateway(config)
    webhook_sender = WebhookSender(config)
    factory = get_async_session_factory()

    need_gateway_call = True

    webhook_url: str = ""
    amount = None
    currency = None

    async with factory() as session:
        service = PaymentService(session, settings=config)
        try:
            payment = await service.mark_as_processing(message.payment_id)
            await session.commit()
            webhook_url = payment.webhook_url
            amount = payment.amount
            currency = payment.currency.value
        except PaymentNotFoundError as error:
            raise NonRetryableError(str(error)) from error
        except PaymentStatusConflictError:
            raw_payment = await service.get_payment_or_none(message.payment_id)
            if raw_payment and raw_payment.status == raw_payment.status.PROCESSING:
                max_allowed_processing_time = config.payment_max_delay * 2
                elapsed_time = (
                        datetime.now(timezone.utc) - raw_payment.created_at
                ).total_seconds()

                if elapsed_time > max_allowed_processing_time:
                    logger.warning(
                        "Платёж %s завис в статусе processing (прошло %.2f сек). Инициируем повторную обработку.",
                        message.payment_id,
                        elapsed_time,
                    )
                    webhook_url = raw_payment.webhook_url
                    amount = raw_payment.amount
                    currency = raw_payment.currency.value
                    need_gateway_call = True
                else:
                    logger.info(
                        "Платёж %s обрабатывается в рамках лимита времени, пропуск",
                        message.payment_id,
                    )
                    return
            else:
                if raw_payment:
                    logger.warning(
                        "Платёж %s уже финализирован, но сообщение повторно обрабатывается. Переотправляем вебхук.",
                        message.payment_id,
                    )
                    payload = WebhookPayload(
                        payment_id=raw_payment.id,
                        status=raw_payment.status,
                        amount=raw_payment.amount,
                        currency=raw_payment.currency.value,
                        processed_at=raw_payment.processed_at
                                     or datetime.now(timezone.utc),
                    )
                    await webhook_sender.send(raw_payment.webhook_url, payload)
                return

    if need_gateway_call:
        gateway_result = await gateway.process_payment(message.payment_id)
        processed_at = datetime.now(timezone.utc)
        new_status = gateway_result.final_status
    else:
        return

    async with factory() as session:
        service = PaymentService(session, settings=config)
        try:
            updated_payment = await service.finalize_payment_status(
                message.payment_id,
                new_status,
                processed_at,
            )
            await session.commit()

            final_status = updated_payment.status
        except PaymentNotFoundError as error:
            raise NonRetryableError(str(error)) from error
        except PaymentStatusConflictError:
            logger.info(
                "Платёж %s уже финализирован конкурентным процессом, пропуск финализации",
                message.payment_id,
            )
            return

    payload = WebhookPayload(
        payment_id=message.payment_id,
        status=final_status,
        amount=amount,
        currency=currency,
        processed_at=processed_at,
    )

    await webhook_sender.send(webhook_url, payload)
    logger.info(
        "Обработка платежа %s завершена со статусом %s",
        message.payment_id,
        new_status.value,
    )
