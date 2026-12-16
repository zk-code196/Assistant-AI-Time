"""user llm provider and model

Revision ID: 0005_llm_provider_model
Revises: 0004_signal_and_notify_status
Create Date: 2026-12-16 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005_llm_provider_model"
down_revision: Union[str, Sequence[str], None] = "0004_signal_and_notify_status"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("llm_provider", sa.String(length=20), nullable=False, server_default="opencode"))
    op.add_column("users", sa.Column("llm_model", sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "llm_model")
    op.drop_column("users", "llm_provider")
