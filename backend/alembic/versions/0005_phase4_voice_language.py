"""Add Phase 4 voice language preferences and message channel/language metadata.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-10
"""
from alembic import op
import sqlalchemy as sa


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("preferred_language", sa.String(10), server_default="en", nullable=False))
    op.add_column("users", sa.Column("preferred_voice_enabled", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("ai_messages", sa.Column("channel", sa.String(15), server_default="text", nullable=False))
    op.add_column("ai_messages", sa.Column("language", sa.String(10), server_default="en", nullable=False))


def downgrade() -> None:
    op.drop_column("ai_messages", "language")
    op.drop_column("ai_messages", "channel")
    op.drop_column("users", "preferred_voice_enabled")
    op.drop_column("users", "preferred_language")
