import asyncio
import random
import uuid
from dataclasses import dataclass
from utils.config.settings import Settings
from utils.database.models import PaymentStatus
from utils.logging.logger import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class PaymentGatewayResult:
    success: bool
    message: str

    @property
    def final_status(self) -> PaymentStatus:
        return PaymentStatus.SUCCEEDED if self.success else PaymentStatus.FAILED


class PaymentGateway:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def process_payment(self, payment_id: uuid.UUID) -> PaymentGatewayResult:
        payment_id_str = str(payment_id)
        delay = random.uniform(
            self._settings.payment_min_delay, self._settings.payment_max_delay
        )
        logger.info(
            "Эмуляция обработки платежа %s, задержка %.2f сек", payment_id_str, delay
        )
        await asyncio.sleep(delay)

        success = random.random() < self._settings.payment_success_rate
        if success:
            logger.info("Платёж %s успешно обработан шлюзом", payment_id_str)
            return PaymentGatewayResult(
                success=True, message="Платёж успешно обработан"
            )

        logger.warning("Платёж %s отклонён шлюзом", payment_id_str)
        return PaymentGatewayResult(
            success=False, message="Платёж отклонён платёжным шлюзом"
        )
