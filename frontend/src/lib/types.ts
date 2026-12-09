export interface Me {
  id: number;
  name: string;
  email: string;
  role: string;
  role_label: string;
  organisation: { id: number; name: string; industry: string; is_demo: boolean } | null;
  workspaces: { id: number; name: string; industry: string; is_demo: boolean }[];
  supplier: { id: number; name: string } | null;
}

export interface SupplierRow {
  id: number;
  name: string;
  industry: string;
  category: string;
  tier: number;
  criticality: number;
  country: string;
  internet_exposed: boolean;
  data_sensitivity: string;
  data_lifetime_years: number;
  migration_years_estimate: number;
  migration_target_date: string | null;
  assessed: boolean;
  last_assessed_at: string | null;
  next_assessment_at: string | null;
  contact_email: string;
  description: string;
  is_demo: boolean;
  status: string;
  status_label: string;
  risk_score: number;
  risk_category: string;
  confidence_score: number;
  confidence_level: string;
  readiness_score: number;
  migration_progress: number;
  blast_radius: number;
  lifetime_urgency: string;
  open_vulnerable: number;
  asset_total: number;
  top_action: string;
}

export interface Factor {
  key: string;
  label: string;
  value: number;
  weight: number;
  contribution: number;
  note: string;
}

export interface Metrics {
  total_suppliers: number;
  assessed_suppliers: number;
  unassessed_suppliers: number;
  assessment_coverage_pct: number;
  crypto_assets: number;
  rsa_ecc_assets: number;
  open_vulnerable_assets: number;
  assets_requiring_assessment: number;
  suppliers_without_inventory: number;
  migrated_assets: number;
  in_progress_assets: number;
  migration_progress_pct: number;
  supplier_readiness_pct: number;
  avg_confidence: number;
  avg_risk: number;
  residual_risk_index: number;
  risk_distribution: Record<string, number>;
  status_distribution: Record<string, number>;
  confidence_distribution: Record<string, number>;
  tier_distribution: Record<string, number>;
  supplier_tiers: number;
  high_risk_dependencies: number;
  critical_downstream_services: number;
  shared_dependencies: number;
  suppliers_incomplete_evidence: number;
  suppliers_unknown_readiness: number;
  hndl_sensitive_assets: number;
  graph_nodes: number;
  graph_edges: number;
  business_services: number;
  applications: number;
}

export interface EventRow {
  id: number;
  supplier_id: number | null;
  supplier_name: string;
  event_type: string;
  severity: string;
  title: string;
  description: string;
  detected_at: string;
  status: string;
  assigned_to: number | null;
  assignee_name: string;
  resolved_at: string | null;
  resolution_note: string;
  trigger: string;
  reassessment_required: boolean;
  is_demo: boolean;
}

export interface EvidenceRow {
  id: number;
  supplier_id: number;
  supplier_name: string;
  evidence_type: string;
  title: string;
  source: string;
  file_name: string | null;
  file_sha256: string | null;
  has_file: boolean;
  verification_status: string;
  issued_at: string;
  expires_at: string | null;
  expired: boolean;
  scope: string[];
  claims_pqc_ready: boolean;
  contradiction: boolean;
  contradiction_note: string;
  signature_reference: number | null;
  confidence_contribution: number;
  notes: string;
  is_demo: boolean;
}

export interface AssetRow {
  id: number;
  supplier_id: number;
  supplier_name: string;
  asset_name: string;
  asset_type: string;
  algorithm: string;
  key_size: number | null;
  usage: string;
  location: string;
  exposure: string;
  data_lifetime_years: number;
  quantum_vulnerable: boolean;
  discovery_source: string;
  verification_status: string;
  cert_expires_at: string | null;
  migration_status: string;
  target_algorithm: string;
  discovered_at: string;
  is_demo: boolean;
}
