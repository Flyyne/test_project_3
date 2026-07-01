import asyncio
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utils.api.schemas import (
    CreatePaymentRequest,
    PaymentCreatedResponse,
    PaymentDetailResponse,
)
from utils.config.settings import Settings, get_settings
from utils.database.models import Payment, PaymentStatus
from utils.exceptions import PaymentNotFoundError, PaymentStatusConflictError
from utils.logging.logger import get_logger
from utils.services.outbox_service import OutboxService

logger = get_logger(__name__)


class PaymentService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._outbox_service = OutboxService(
            session,
            max_retries=self._settings.outbox_max_retries,
            lock_timeout_seconds=self._settings.outbox_lock_timeout_seconds,
        )

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def create_payment(
        self,
        request: CreatePaymentRequest,
        idempotency_key: str,
    ) -> PaymentCreatedResponse:

        payment = Payment(
            amount=request.amount,
            currency=request.currency,
            description=request.description,
            metadata_=request.metadata,
            status=PaymentStatus.PENDING,
            idempotency_key=idempotency_key,
            webhook_url=str(request.webhook_url),
        )
        self._session.add(payment)
        await self._session.flush()

        await self._outbox_service.create_payment_event(payment.id)
        logger.info("Создан платёж %s со статусом pending", payment.id)
        return self._to_created_response(payment)

    async def get_payment(self, payment_id: uuid.UUID) -> PaymentDetailResponse:
        payment = await self._get_by_id(payment_id)
        if payment is None:
            raise PaymentNotFoundError(f"Платёж {payment_id} не найден")
        return PaymentDetailResponse.from_payment(payment)

    async def get_payment_or_none(self, payment_id: uuid.UUID) -> Payment | None:
        return await self._get_by_id(payment_id)

    async def get_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        result = await self._session.execute(
            select(Payment).where(Payment.idempotency_key == idempotency_key)
        )
        return result.scalar_one_or_none()

    async def wait_for_created_response_by_idempotency_key(
        self,
        idempotency_key: str,
        max_attempts: int = 5,
        base_delay: float = 0.05,
    ) -> PaymentCreatedResponse:
        for attempt in range(max_attempts):
            self._session.expire_all()

            payment = await self.get_by_idempotency_key(idempotency_key)
            if payment is not None:
                return self._to_created_response(payment)
            await asyncio.sleep(base_delay * (2**attempt))

        raise PaymentNotFoundError(
            f"Платёж с idempotency_key {idempotency_key} не найден после IntegrityError"
        )

    async def mark_as_processing(self, payment_id: uuid.UUID) -> Payment:
        payment = await self._get_payment_for_update(payment_id)
        self._ensure_can_start_processing(payment)
        payment.status = PaymentStatus.PROCESSING
        await self._session.flush()
        logger.info("Платёж %s переведён в статус processing", payment_id)
        return payment

    async def finalize_payment_status(
        self,
        payment_id: uuid.UUID,
        status: PaymentStatus,
        processed_at: datetime,
    ) -> Payment:
        payment = await self._get_payment_for_update(payment_id)
        if payment.status != PaymentStatus.PROCESSING:
            raise PaymentStatusConflictError(
                f"Платёж {payment_id} не в статусе processing, текущий: {payment.status.value}"
            )
        if payment.processed_at is not None:
            raise PaymentStatusConflictError(
                f"Платёж {payment_id} уже имеет processed_at"
            )

        payment.status = status
        payment.processed_at = processed_at
        await self._session.flush()
        logger.info("Обновлён статус платежа %s: %s", payment_id, status.value)
        return payment

    async def _get_by_id(self, payment_id: uuid.UUID) -> Payment | None:
        result = await self._session.execute(
            select(Payment).where(Payment.id == payment_id)
        )
        return result.scalar_one_or_none()

    async def _get_payment_for_update(self, payment_id: uuid.UUID) -> Payment:
        result = await self._session.execute(
            select(Payment).where(Payment.id == payment_id).with_for_update()
        )
        payment = result.scalar_one_or_none()
        if payment is None:
            raise PaymentNotFoundError(f"Платёж {payment_id} не найден")
        return payment

    @staticmethod
    def _ensure_can_start_processing(payment: Payment) -> None:
        if payment.status != PaymentStatus.PENDING:
            raise PaymentStatusConflictError(
                f"Платёж {payment.id} уже обработан со статусом {payment.status.value}"
            )
        if payment.processed_at is not None:
            raise PaymentStatusConflictError(
                f"Платёж {payment.id} уже имеет processed_at"
            )

    @staticmethod
    def _to_created_response(payment: Payment) -> PaymentCreatedResponse:
        return PaymentCreatedResponse(
            payment_id=payment.id,
            status=payment.status,
            created_at=payment.created_at,
        )
