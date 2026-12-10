"""Add organisation size, description, and onboarding_completed flag.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10 18:50:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("organisations", sa.Column("size_band", sa.String(length=40), nullable=False, server_default=""))
    op.add_column("organisations", sa.Column("description", sa.Text(), nullable=False, server_default=""))
    op.add_column("organisations", sa.Column("onboarding_completed", sa.Boolean(), nullable=False, server_default="true"))


def downgrade() -> None:
    op.drop_column("organisations", "onboarding_completed")
    op.drop_column("organisations", "description")
    op.drop_column("organisations", "size_band")
