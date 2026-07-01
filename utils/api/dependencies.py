import re
from typing import Annotated
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from utils.config.settings import Settings, get_settings
from utils.database.session import get_session
from utils.services.payment_service import PaymentService

IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[\w.-]+$", re.ASCII)


async def verify_api_key(
    x_api_key: Annotated[str, Header(alias="X-API-Key")],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:

    if x_api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный API-ключ",
        )
    return x_api_key


async def get_idempotency_key(
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:

    key = idempotency_key.strip()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Заголовок Idempotency-Key обязателен",
        )
    if len(key) > settings.idempotency_key_max_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Idempotency-Key не должен превышать "
                f"{settings.idempotency_key_max_length} символов"
            ),
        )
    if not IDEMPOTENCY_KEY_PATTERN.fullmatch(key):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key может содержать только латинские буквы, цифры, '-', '_' и '.'",
        )
    return key


async def get_payment_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PaymentService:
    return PaymentService(session)


ApiKeyDep = Annotated[str, Depends(verify_api_key)]
IdempotencyKeyDep = Annotated[str, Depends(get_idempotency_key)]
PaymentServiceDep = Annotated[PaymentService, Depends(get_payment_service)]
