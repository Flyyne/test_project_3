from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "002_outbox_retry_and_indexes"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_payments_idempotency_key", table_name="payments")
    op.create_unique_constraint(
        "uq_payments_idempotency_key", "payments", ["idempotency_key"]
    )
    op.create_index("ix_payments_status", "payments", ["status"], unique=False)
    op.create_index("ix_payments_created_at", "payments", ["created_at"], unique=False)

    op.add_column(
        "outbox",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "outbox", sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.alter_column("outbox", "retry_count", server_default=None)


def downgrade() -> None:
    op.drop_column("outbox", "locked_at")
    op.drop_column("outbox", "retry_count")
    op.drop_index("ix_payments_created_at", table_name="payments")
    op.drop_index("ix_payments_status", table_name="payments")
    op.drop_constraint("uq_payments_idempotency_key", "payments", type_="unique")
    op.create_index(
        "ix_payments_idempotency_key", "payments", ["idempotency_key"], unique=True
    )
