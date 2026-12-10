"""Add Phase 6 Predictive Intelligence tables (early_warning_alerts, prediction_snapshots, simulation_scenarios).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10
"""
from alembic import op
import sqlalchemy as sa


revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "early_warning_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alert_key", sa.String(160), nullable=False),
        sa.Column("category", sa.String(60), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("severity", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("confidence_level", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("affected_asset_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_entity_id", sa.Integer(), sa.ForeignKey("entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("service_entity_id", sa.Integer(), sa.ForeignKey("entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("supporting_evidence", sa.Text(), nullable=False, server_default=""),
        sa.Column("missing_info", sa.Text(), nullable=False, server_default=""),
        sa.Column("recommended_action", sa.Text(), nullable=False, server_default=""),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organisation_id", "alert_key", name="uq_early_warning_org_key"),
    )
    op.create_index("ix_early_warning_alerts_organisation_id", "early_warning_alerts", ["organisation_id"])
    op.create_index("ix_early_warning_alerts_category", "early_warning_alerts", ["category"])
    op.create_index("ix_early_warning_alerts_severity", "early_warning_alerts", ["severity"])
    op.create_index("ix_early_warning_alerts_status", "early_warning_alerts", ["status"])

    op.create_table(
        "prediction_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("horizon_months", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("sufficient_data", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("methodology", sa.String(120), nullable=False, server_default=""),
        sa.Column("confidence_level", sa.String(20), nullable=False, server_default="low"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("forecasts", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("assumptions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("limitations", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_prediction_snapshots_organisation_id", "prediction_snapshots", ["organisation_id"])

    op.create_table(
        "simulation_scenarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("changes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("baseline_summary", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("simulated_summary", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("delta_summary", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("notes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_simulation_scenarios_organisation_id", "simulation_scenarios", ["organisation_id"])


def downgrade() -> None:
    op.drop_table("simulation_scenarios")
    op.drop_table("prediction_snapshots")
    op.drop_table("early_warning_alerts")
