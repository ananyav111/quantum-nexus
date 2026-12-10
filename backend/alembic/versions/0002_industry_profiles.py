"""Add multi-industry fields to organisations.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10 15:40:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organisations",
        sa.Column("industry_key", sa.String(length=60), nullable=False, server_default="banking_finance"),
    )
    op.add_column(
        "organisations",
        sa.Column("industry_config", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.execute(
        "UPDATE organisations SET industry_key = 'healthcare' WHERE lower(industry) LIKE '%health%'"
    )


def downgrade() -> None:
    op.drop_column("organisations", "industry_config")
    op.drop_column("organisations", "industry_key")
