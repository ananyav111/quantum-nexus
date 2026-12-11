"""Add Phase 7 Migration Copilot, HiGHS Optimisation Runs, and Migration Budget Scenarios tables.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-11
"""
from alembic import op
import sqlalchemy as sa


revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "migration_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rec_key", sa.String(160), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("crypto_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("discovery_id", sa.Integer(), sa.ForeignKey("crypto_discoveries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_entity_id", sa.Integer(), sa.ForeignKey("entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("asset_name", sa.String(255), nullable=False),
        sa.Column("current_algorithm", sa.String(80), nullable=False),
        sa.Column("key_size", sa.Integer(), nullable=True),
        sa.Column("usage", sa.String(40), nullable=False, server_default="key_exchange"),
        sa.Column("purpose_class", sa.String(40), nullable=False, server_default="key_establishment"),
        sa.Column("recommended_target", sa.String(160), nullable=False),
        sa.Column("target_standard", sa.String(80), nullable=False, server_default=""),
        sa.Column("approved_production_config", sa.String(160), nullable=False, server_default=""),
        sa.Column("priority_tier", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("priority_score", sa.Float(), nullable=False, server_default="50.0"),
        sa.Column("priority_override", sa.String(20), nullable=True),
        sa.Column("override_justification", sa.Text(), nullable=False, server_default=""),
        sa.Column("workflow_status", sa.String(30), nullable=False, server_default="not_started"),
        sa.Column("owner", sa.String(160), nullable=False, server_default=""),
        sa.Column("deadline_date", sa.Date(), nullable=True),
        sa.Column("estimated_effort_hours", sa.Float(), nullable=False, server_default="14.0"),
        sa.Column("estimated_cost", sa.Float(), nullable=False, server_default="2000.0"),
        sa.Column("required_resources", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("dependencies", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("compatibility_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("validation_requirements", sa.Text(), nullable=False, server_default=""),
        sa.Column("rollback_considerations", sa.Text(), nullable=False, server_default=""),
        sa.Column("completion_criteria", sa.Text(), nullable=False, server_default=""),
        sa.Column("implementation_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("priority_breakdown", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organisation_id", "rec_key", name="uq_mig_rec_org_key"),
    )
    op.create_index("ix_migration_recommendations_organisation_id", "migration_recommendations", ["organisation_id"])
    op.create_index("ix_migration_recommendations_asset_id", "migration_recommendations", ["asset_id"])
    op.create_index("ix_migration_recommendations_supplier_id", "migration_recommendations", ["supplier_id"])
    op.create_index("ix_migration_recommendations_priority_tier", "migration_recommendations", ["priority_tier"])
    op.create_index("ix_migration_recommendations_workflow_status", "migration_recommendations", ["workflow_status"])

    op.create_table(
        "migration_optimisation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("objective_mode", sa.String(40), nullable=False, server_default="balanced"),
        sa.Column("constraints_input", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("solver_name", sa.String(80), nullable=False, server_default="HiGHS highspy"),
        sa.Column("solver_status", sa.String(30), nullable=False, server_default="optimal"),
        sa.Column("solver_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("solve_time_ms", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("objective_value", sa.Float(), nullable=True),
        sa.Column("selected_rec_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("schedule", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("summary", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_migration_optimisation_runs_organisation_id", "migration_optimisation_runs", ["organisation_id"])

    op.create_table(
        "migration_budget_scenarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("scenario_type", sa.String(30), nullable=False, server_default="custom"),
        sa.Column("currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column("assumptions", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("breakdown", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("total_cost", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("budget_utilisation_pct", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_migration_budget_scenarios_organisation_id", "migration_budget_scenarios", ["organisation_id"])


def downgrade() -> None:
    op.drop_table("migration_budget_scenarios")
    op.drop_table("migration_optimisation_runs")
    op.drop_table("migration_recommendations")
