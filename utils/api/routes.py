import uuid
from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError
from utils.api.dependencies import ApiKeyDep, IdempotencyKeyDep, PaymentServiceDep
from utils.api.schemas import (
    CreatePaymentRequest,
    PaymentCreatedResponse,
    PaymentDetailResponse,
)
from utils.exceptions import PaymentNotFoundError
from utils.logging.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])


@router.post(
    "",
    response_model=PaymentCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_payment(
    request: CreatePaymentRequest,
    service: PaymentServiceDep,
    _api_key: ApiKeyDep,
    idempotency_key: IdempotencyKeyDep,
) -> PaymentCreatedResponse:

    try:
        return await service.create_payment(request, idempotency_key)
    except IntegrityError as error:
        await service.rollback()

        logger.warning(
            "IntegrityError при создании платежа (гонка idempotency_key): %s",
            idempotency_key,
        )
        try:
            return await service.wait_for_created_response_by_idempotency_key(
                idempotency_key
            )
        except PaymentNotFoundError as not_found_error:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Платеж создается другим запросом. Попробуйте позже.",
            ) from not_found_error


@router.get("/{payment_id}", response_model=PaymentDetailResponse)
async def get_payment(
    payment_id: uuid.UUID,
    _api_key: ApiKeyDep,
    service: PaymentServiceDep,
) -> PaymentDetailResponse:
    try:
        return await service.get_payment(payment_id)
    except PaymentNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
