from decimal import Decimal
import pytest
from pydantic import ValidationError
from utils.api.schemas import CreatePaymentRequest
from utils.database.models import Currency


@pytest.mark.parametrize(
    "amount,currency,description,expected_valid",
    [
        ("100.00", Currency.RUB, "Оплата", True),
        ("0.01", Currency.USD, "Минимум", True),
        ("0", Currency.EUR, "Ноль", False),
        ("-10.00", Currency.RUB, "Отрицательная", False),
    ],
)
def test_create_payment_request_validation(
    amount: str,
    currency: Currency,
    description: str,
    expected_valid: bool,
) -> None:
    data = {
        "amount": Decimal(amount),
        "currency": currency,
        "description": description,
        "metadata": {},
        "webhook_url": "https://example.com/hook",
    }

    if expected_valid:
        request = CreatePaymentRequest(**data)
        assert request.amount == Decimal(amount)
    else:
        with pytest.raises(ValidationError):
            CreatePaymentRequest(**data)
