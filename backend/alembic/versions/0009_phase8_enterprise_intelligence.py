"""Add Phase 8 Enterprise Intelligence, Governance & Security tables and additive Audit/Attestation columns.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-11
"""
from alembic import op
import sqlalchemy as sa


revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("attestations", sa.Column("trust_level", sa.String(30), nullable=False, server_default="self_declared"))
    op.add_column("attestations", sa.Column("claim_category", sa.String(60), nullable=False, server_default="pqc_readiness"))
    op.add_column("attestations", sa.Column("verification_history", sa.JSON(), nullable=False, server_default="[]"))

    op.add_column("audit_logs", sa.Column("result", sa.String(20), nullable=False, server_default="success"))
    op.add_column("audit_logs", sa.Column("correlation_id", sa.String(64), nullable=False, server_default=""))
    op.add_column("audit_logs", sa.Column("prev_hash", sa.String(64), nullable=False, server_default=""))
    op.add_column("audit_logs", sa.Column("entry_hash", sa.String(64), nullable=False, server_default=""))

    op.create_table(
        "supplier_collab_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("request_type", sa.String(50), nullable=False, server_default="pqc_readiness"),
        sa.Column("status", sa.String(30), nullable=False, server_default="requested"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("supplier_payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("evidence_id", sa.Integer(), sa.ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True),
        sa.Column("attestation_id", sa.Integer(), sa.ForeignKey("attestations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_supplier_collab_requests_organisation_id", "supplier_collab_requests", ["organisation_id"])
    op.create_index("ix_supplier_collab_requests_supplier_id", "supplier_collab_requests", ["supplier_id"])
    op.create_index("ix_supplier_collab_requests_status", "supplier_collab_requests", ["status"])

    op.create_table(
        "executive_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("problem_statement", sa.Text(), nullable=False, server_default=""),
        sa.Column("business_justification", sa.Text(), nullable=False, server_default=""),
        sa.Column("supporting_evidence", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("proposed_actions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("owner", sa.String(160), nullable=False, server_default=""),
        sa.Column("deadline_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending_approval"),
        sa.Column("decision_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_executive_decisions_organisation_id", "executive_decisions", ["organisation_id"])
    op.create_index("ix_executive_decisions_status", "executive_decisions", ["status"])

    op.create_table(
        "readiness_score_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("status_label", sa.String(40), nullable=False, server_default="Insufficient Data"),
        sa.Column("data_completeness_pct", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("confidence_level", sa.String(20), nullable=False, server_default="low"),
        sa.Column("weights", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("dimensions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("captured_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_readiness_score_snapshots_organisation_id", "readiness_score_snapshots", ["organisation_id"])

    op.create_table(
        "compliance_controls",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("framework", sa.String(80), nullable=False),
        sa.Column("framework_version", sa.String(60), nullable=False, server_default="Final 2024"),
        sa.Column("source_url", sa.String(300), nullable=False, server_default=""),
        sa.Column("requirement_id", sa.String(60), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("applicability", sa.String(40), nullable=False, server_default="applicable"),
        sa.Column("status", sa.String(30), nullable=False, server_default="not_assessed"),
        sa.Column("supporting_evidence_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("verification_status", sa.String(30), nullable=False, server_default="unverified"),
        sa.Column("owner", sa.String(160), nullable=False, server_default=""),
        sa.Column("last_assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_date", sa.Date(), nullable=True),
        sa.Column("gap_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("remediation_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organisation_id", "framework", "requirement_id", name="uq_compliance_org_req"),
    )
    op.create_index("ix_compliance_controls_organisation_id", "compliance_controls", ["organisation_id"])
    op.create_index("ix_compliance_controls_framework", "compliance_controls", ["framework"])
    op.create_index("ix_compliance_controls_status", "compliance_controls", ["status"])

    op.create_table(
        "supplier_comparison_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_name", sa.String(200), nullable=False),
        sa.Column("linked_supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_label", sa.String(40), nullable=False, server_default="manual_entry"),
        sa.Column("weights_used", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("factors", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("total_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("missing_info", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("shortlisted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_supplier_comparison_entries_organisation_id", "supplier_comparison_entries", ["organisation_id"])

    op.create_table(
        "webhook_connectors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("secret_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("event_subscriptions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("min_severity", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("recipient_emails", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("confirmed_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhook_connectors_organisation_id", "webhook_connectors", ["organisation_id"])

    op.create_table(
        "webhook_delivery_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connector_id", sa.Integer(), sa.ForeignKey("webhook_connectors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("payload_summary", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("signature_header", sa.String(140), nullable=False, server_default=""),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(30), nullable=False, server_default="skipped_inactive"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhook_delivery_logs_organisation_id", "webhook_delivery_logs", ["organisation_id"])
    op.create_index("ix_webhook_delivery_logs_connector_id", "webhook_delivery_logs", ["connector_id"])

    op.create_table(
        "procurement_clause_drafts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("industry_key", sa.String(60), nullable=False, server_default="banking"),
        sa.Column("supplier_type", sa.String(80), nullable=False, server_default="software_vendor"),
        sa.Column("clause_category", sa.String(80), nullable=False),
        sa.Column("standards", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("migration_expectations", sa.Text(), nullable=False, server_default=""),
        sa.Column("purpose", sa.Text(), nullable=False, server_default=""),
        sa.Column("draft_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("assumptions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("negotiation_notes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("missing_info", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_procurement_clause_drafts_organisation_id", "procurement_clause_drafts", ["organisation_id"])

    op.create_table(
        "remediation_sla_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("source_type", sa.String(50), nullable=False, server_default="risk"),
        sa.Column("source_id", sa.String(80), nullable=False, server_default=""),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("priority", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("owner", sa.String(160), nullable=False, server_default=""),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(30), nullable=False, server_default="open"),
        sa.Column("remediation_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("closure_evidence", sa.Text(), nullable=False, server_default=""),
        sa.Column("verified_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("audit_history", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_remediation_sla_tasks_organisation_id", "remediation_sla_tasks", ["organisation_id"])
    op.create_index("ix_remediation_sla_tasks_supplier_id", "remediation_sla_tasks", ["supplier_id"])
    op.create_index("ix_remediation_sla_tasks_priority", "remediation_sla_tasks", ["priority"])
    op.create_index("ix_remediation_sla_tasks_due_date", "remediation_sla_tasks", ["due_date"])
    op.create_index("ix_remediation_sla_tasks_status", "remediation_sla_tasks", ["status"])


def downgrade() -> None:
    op.drop_table("remediation_sla_tasks")
    op.drop_table("procurement_clause_drafts")
    op.drop_table("webhook_delivery_logs")
    op.drop_table("webhook_connectors")
    op.drop_table("supplier_comparison_entries")
    op.drop_table("compliance_controls")
    op.drop_table("readiness_score_snapshots")
    op.drop_table("executive_decisions")
    op.drop_table("supplier_collab_requests")
    op.drop_column("audit_logs", "entry_hash")
    op.drop_column("audit_logs", "prev_hash")
    op.drop_column("audit_logs", "correlation_id")
    op.drop_column("audit_logs", "result")
    op.drop_column("attestations", "verification_history")
    op.drop_column("attestations", "claim_category")
    op.drop_column("attestations", "trust_level")
