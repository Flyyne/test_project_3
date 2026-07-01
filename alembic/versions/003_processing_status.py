from typing import Sequence, Union
from alembic import op

revision: str = "003_processing_status"
down_revision: Union[str, None] = "002_outbox_retry_and_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE payment_status_enum ADD VALUE IF NOT EXISTS 'processing'")


def downgrade() -> None:
    pass
