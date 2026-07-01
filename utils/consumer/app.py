import asyncio
import signal
from contextlib import suppress
from typing import Any
from faststream import FastStream
from faststream.rabbit import RabbitBroker, RabbitQueue
from utils.config.settings import Settings, get_settings
from utils.consumer.handler import PaymentMessage, process_payment_message
from utils.exceptions import NonRetryableError
from utils.logging.logger import get_logger, setup_logging

logger = get_logger(__name__)

_broker: RabbitBroker | None = None


def get_broker(settings: Settings | None = None) -> RabbitBroker:
    global _broker
    if _broker is None:
        config = settings or get_settings()
        _broker = RabbitBroker(config.rabbitmq_url)
    return _broker


def reset_broker() -> None:
    global _broker
    _broker = None


async def handle_payment_message(message: PaymentMessage, settings: Settings) -> None:
    logger.info("Получено сообщение для платежа %s", message.payment_id)
    try:
        await process_payment_message(message, settings=settings)
    except NonRetryableError as error:
        logger.error(
            "Неповторяемая ошибка для платежа %s: %s", message.payment_id, error
        )


async def handle_dead_letter_message(
        message: PaymentMessage,
        settings: Settings,
) -> None:
    logger.error(
        "Сообщение для платежа %s попало в DLQ %s после %d неудачных попыток",
        message.payment_id,
        settings.payments_dlq,
        settings.consumer_max_retries,
    )


def create_consumer_app(
        settings: Settings | None = None,
        broker: RabbitBroker | None = None,
) -> FastStream:
    config = settings or get_settings()
    rabbit_broker = broker or get_broker(config)
    app = FastStream(rabbit_broker)

    @rabbit_broker.subscriber(
        queue=RabbitQueue(
            config.payments_queue,
            durable=True,
            arguments={
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": config.payments_dlq,
            },
        ),
        retry=config.consumer_max_retries,
    )
    async def handle_payment(message: PaymentMessage) -> None:
        await handle_payment_message(message, config)

    @rabbit_broker.subscriber(
        queue=RabbitQueue(config.payments_dlq, durable=True),
    )
    async def handle_dead_letter(message: PaymentMessage) -> None:
        await handle_dead_letter_message(message, config)

    return app


def run_consumer_app() -> None:
    setup_logging()
    settings = get_settings()
    from utils.database.session import configure_database

    configure_database(settings.database_url)
    app = create_consumer_app(settings)
    shutdown_event = asyncio.Event()

    def _request_shutdown(*args: Any) -> None:
        logger.info("Получен сигнал завершения, останавливаем consumer")
        shutdown_event.set()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_shutdown)
        except NotImplementedError:
            signal.signal(sig, _request_shutdown)

    async def _run() -> None:
        run_task = asyncio.create_task(app.run())
        await shutdown_event.wait()
        run_task.cancel()
        with suppress(asyncio.CancelledError):
            await run_task
        logger.info("Consumer корректно остановлен")

    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()
