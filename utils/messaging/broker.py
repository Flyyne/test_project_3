import asyncio
from faststream.rabbit import RabbitBroker
from utils.logging.logger import get_logger

logger = get_logger(__name__)


async def connect_broker_with_retry(
    broker: RabbitBroker,
    max_retries: int = 5,
    base_delay: float = 1.0,
) -> None:

    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            await broker.connect()
            logger.info("Подключение к RabbitMQ установлено")
            return
        except Exception as error:
            last_error = error
            logger.warning(
                "Ошибка подключения к RabbitMQ (попытка %d/%d): %s",
                attempt,
                max_retries,
                error,
            )
            if attempt < max_retries:
                await asyncio.sleep(base_delay * (2 ** (attempt - 1)))

    raise RuntimeError("Не удалось подключиться к RabbitMQ") from last_error
