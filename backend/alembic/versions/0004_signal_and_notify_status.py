"""profile and run delivery status

Revision ID: 0004_signal_and_notify_status
Revises: 0003_profile_and_secrets
Create Date: 2026-12-14 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0004_signal_and_notify_status"
down_revision: Union[str, Sequence[str], None] = "0003_profile_and_secrets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("signal_account", sa.String(length=40), nullable=True))
    op.add_column(
        "task_runs",
        sa.Column(
            "notify_status_json",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
    )


def downgrade() -> None:
    op.drop_column("task_runs", "notify_status_json")
    op.drop_column("users", "signal_account")
