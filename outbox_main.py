import asyncio
from contextlib import suppress
from faststream.rabbit import RabbitBroker
from utils.config.settings import get_settings
from utils.database.session import configure_database, dispose_database
from utils.logging.logger import get_logger, setup_logging
from utils.messaging.broker import connect_broker_with_retry
from utils.outbox.publisher import OutboxPublisher

logger = get_logger(__name__)


async def run_outbox_worker() -> None:
    setup_logging()
    settings = get_settings()
    configure_database(settings.database_url)

    broker = RabbitBroker(settings.rabbitmq_url)
    await connect_broker_with_retry(broker)
    publisher = OutboxPublisher(settings, broker)

    try:
        await publisher.start()
    finally:
        await publisher.stop()
        with suppress(Exception):
            await broker.close()
        with suppress(Exception):
            await dispose_database()
        logger.info("Outbox-worker остановлен")


def run_outbox_worker_app() -> None:
    asyncio.run(run_outbox_worker())


if __name__ == "__main__":
    run_outbox_worker_app()
