import os
import uuid
from collections.abc import AsyncGenerator, Generator
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from utils.api.dependencies import get_payment_service
from utils.api.routes import router
from utils.config.settings import Settings, get_settings
from utils.database.models import Currency, Payment, PaymentStatus
from utils.services.payment_service import PaymentService


@pytest.fixture(autouse=True)
def configure_test_env() -> Generator[None, None, None]:
    os.environ["API_KEY"] = "test-api-key"
    os.environ["DATABASE_URL"] = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/payments_test"
    )
    os.environ["RABBITMQ_URL"] = "amqp://guest:guest@localhost:5672/"
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def test_settings() -> Settings:
    return get_settings()


@pytest.fixture
def sample_payment() -> Payment:
    return Payment(
        id=uuid.uuid4(),
        amount=Decimal("100.00"),
        currency=Currency.RUB,
        description="Тестовый платёж",
        metadata_={"order_id": "1"},
        status=PaymentStatus.PENDING,
        idempotency_key="test-key-1",
        webhook_url="https://example.com/webhook",
        created_at=datetime.now(timezone.utc),
        processed_at=None,
    )


@pytest.fixture
def mock_session() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.flush = AsyncMock()
    session.add = MagicMock()
    return session


@pytest.fixture
def mock_payment_service(
    mock_session: AsyncMock,
    test_settings: Settings,
) -> PaymentService:
    return PaymentService(mock_session, settings=test_settings)


@pytest.fixture
async def api_client(
    mock_payment_service: PaymentService,
) -> AsyncGenerator[AsyncClient, None]:
    app = FastAPI()
    app.include_router(router)

    async def override_payment_service() -> PaymentService:
        return mock_payment_service

    app.dependency_overrides[get_payment_service] = override_payment_service

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
