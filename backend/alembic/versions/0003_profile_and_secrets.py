"""profile token version and encrypted task secrets

Revision ID: 0003_profile_and_secrets
Revises: 0002_verification_codes
Create Date: 2026-12-13 00:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003_profile_and_secrets"
down_revision: Union[str, Sequence[str], None] = "0002_verification_codes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("tasks", sa.Column("secrets_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tasks", "secrets_encrypted")
    op.drop_column("users", "token_version")
