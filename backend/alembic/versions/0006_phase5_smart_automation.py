"""Add Phase 5 Smart Automation tables (onboarding_states, discovered_suppliers, crypto_discoveries, evidence_tasks).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-10
"""
from alembic import op
import sqlalchemy as sa


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("entities", sa.Column("metadata_json", sa.JSON(), server_default="{}", nullable=False))

    op.create_table(
        "onboarding_states",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("completed_steps", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("skipped_steps", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("step_data", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organisation_id", name="uq_onboarding_org"),
    )
    op.create_index("ix_onboarding_states_organisation_id", "onboarding_states", ["organisation_id"])

    op.create_table(
        "discovered_suppliers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("industry", sa.String(100), nullable=False, server_default="Technology"),
        sa.Column("category", sa.String(50), nullable=False, server_default="software_vendor"),
        sa.Column("country", sa.String(80), nullable=False, server_default=""),
        sa.Column("criticality", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("services_provided", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("applications_supported", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("crypto_dependencies", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("data_source", sa.String(120), nullable=False, server_default="manual"),
        sa.Column("source_document_id", sa.Integer(), sa.ForeignKey("document_analyses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="55"),
        sa.Column("confidence_level", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(20), nullable=False, server_default="discovered"),
        sa.Column("duplicate_of_supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("linked_supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_discovered_suppliers_organisation_id", "discovered_suppliers", ["organisation_id"])
    op.create_index("ix_discovered_suppliers_status", "discovered_suppliers", ["status"])

    op.create_table(
        "crypto_discoveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_entity_id", sa.Integer(), sa.ForeignKey("entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("service_entity_id", sa.Integer(), sa.ForeignKey("entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_type", sa.String(40), nullable=False, server_default="document"),
        sa.Column("source_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("source_document_id", sa.Integer(), sa.ForeignKey("document_analyses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("asset_name", sa.String(255), nullable=False),
        sa.Column("asset_type", sa.String(40), nullable=False, server_default="algorithm"),
        sa.Column("algorithm", sa.String(80), nullable=False),
        sa.Column("key_size", sa.Integer(), nullable=True),
        sa.Column("usage", sa.String(30), nullable=False, server_default="key_exchange"),
        sa.Column("location", sa.String(255), nullable=False, server_default=""),
        sa.Column("cert_subject", sa.String(300), nullable=False, server_default=""),
        sa.Column("cert_issuer", sa.String(300), nullable=False, server_default=""),
        sa.Column("cert_not_before", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cert_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signature_algorithm", sa.String(120), nullable=False, server_default=""),
        sa.Column("public_key_algorithm", sa.String(80), nullable=False, server_default=""),
        sa.Column("tls_reference", sa.String(120), nullable=False, server_default=""),
        sa.Column("classification", sa.String(30), nullable=False, server_default="unknown"),
        sa.Column("quantum_vulnerable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("confidence_level", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("evidence_snippet", sa.String(300), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending_review"),
        sa.Column("imported_asset_id", sa.Integer(), sa.ForeignKey("crypto_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_crypto_discoveries_organisation_id", "crypto_discoveries", ["organisation_id"])
    op.create_index("ix_crypto_discoveries_status", "crypto_discoveries", ["status"])

    op.create_table(
        "evidence_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_entity_id", sa.Integer(), sa.ForeignKey("entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_risk", sa.String(200), nullable=False, server_default=""),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("assigned_owner", sa.String(160), nullable=False, server_default=""),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="not_requested"),
        sa.Column("evidence_id", sa.Integer(), sa.ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True),
        sa.Column("document_analysis_id", sa.Integer(), sa.ForeignKey("document_analyses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version_history", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evidence_tasks_organisation_id", "evidence_tasks", ["organisation_id"])
    op.create_index("ix_evidence_tasks_category", "evidence_tasks", ["category"])
    op.create_index("ix_evidence_tasks_status", "evidence_tasks", ["status"])


def downgrade() -> None:
    op.drop_table("evidence_tasks")
    op.drop_table("crypto_discoveries")
    op.drop_table("discovered_suppliers")
    op.drop_table("onboarding_states")
    op.drop_column("entities", "metadata_json")
