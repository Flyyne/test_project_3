import asyncio
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
import httpx
from utils.config.settings import Settings
from utils.database.models import PaymentStatus
from utils.logging.logger import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class WebhookPayload:
    payment_id: uuid.UUID
    status: PaymentStatus
    amount: Decimal
    currency: str
    processed_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "payment_id": str(self.payment_id),
            "status": self.status.value,
            "amount": str(self.amount),
            "currency": self.currency,
            "processed_at": self.processed_at.isoformat(),
        }


class WebhookSender:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send(self, webhook_url: str, payload: WebhookPayload) -> None:
        last_error: Exception | None = None
        started_at = time.monotonic()

        async with httpx.AsyncClient() as client:
            for attempt in range(1, self._settings.webhook_max_retries + 1):
                elapsed = time.monotonic() - started_at
                if elapsed >= self._settings.webhook_total_timeout:
                    raise RuntimeError(
                        f"Превышен общий таймаут webhook ({self._settings.webhook_total_timeout}s) "
                        f"для платежа {payload.payment_id}"
                    ) from last_error

                time_left = max(0.1, self._settings.webhook_total_timeout - elapsed)

                try:
                    response = await client.post(
                        webhook_url,
                        json=payload.to_dict(),
                        timeout=time_left,
                    )
                    response.raise_for_status()
                    logger.info(
                        "Webhook для платежа %s успешно отправлен (попытка %d)",
                        payload.payment_id,
                        attempt,
                    )
                    return
                except httpx.HTTPError as error:
                    last_error = error
                    logger.warning(
                        "Ошибка отправки webhook для платежа %s (попытка %d): %s",
                        payload.payment_id,
                        attempt,
                        error,
                    )
                    if attempt < self._settings.webhook_max_retries:
                        delay = self._settings.webhook_base_delay * (2 ** (attempt - 1))
                        await asyncio.sleep(delay)

        raise RuntimeError(
            f"Не удалось отправить webhook для платежа {payload.payment_id} "
            f"после {self._settings.webhook_max_retries} попыток"
        ) from last_error
