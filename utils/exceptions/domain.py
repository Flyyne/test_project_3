class DomainError(Exception):

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class PaymentNotFoundError(DomainError):
    pass


class PaymentStatusConflictError(DomainError):
    pass


class NonRetryableError(DomainError):
    pass
