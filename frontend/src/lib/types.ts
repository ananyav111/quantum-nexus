export interface IndustryCategoryMeta {
  key: string;
  label: string;
  default_criticality: number;
  typical_lifetime_years: number;
  impact_note: string;
}

export interface IndustryProfile {
  industry_key: string;
  label: string;
  impact_explanation: string;
  hndl_focus: string;
  criticality_scale: Record<string, string>;
  evidence_priorities: string[];
}

export interface IndustryTemplate {
  key: string;
  label: string;
  summary: string;
  impact_explanation: string;
  hndl_focus: string;
  criticality_scale: Record<string, string>;
  evidence_priorities: string[];
  supplier_categories: IndustryCategoryMeta[];
  assessment_questions: { key: string; label: string; type: string; options?: string[] }[];
}

export interface Me {
  id: number;
  name: string;
  email: string;
  role: string;
  role_label: string;
  preferred_ai_mode?: "beginner" | "analyst" | "executive";
  preferred_language?: "en" | "hi" | "kn";
  preferred_voice_enabled?: boolean;
  organisation: {
    id: number;
    name: string;
    industry: string;
    industry_key?: string;
    is_demo: boolean;
    onboarding_completed?: boolean;
    size_band?: string;
    region?: string;
    description?: string;
  } | null;
  workspaces: { id: number; name: string; industry: string; industry_key?: string; is_demo: boolean; onboarding_completed?: boolean }[];
  supplier: { id: number; name: string } | null;
  has_demo?: boolean;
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

export type AiMode = "beginner" | "analyst" | "executive";

export interface AiCitation {
  kind?: string;
  chunk_id?: number;
  document_id?: number;
  title: string;
  publisher: string;
  publication_date: string;
  version: string;
  source_url: string;
  section: string;
  score?: number;
}

export interface AiWorkspaceRef {
  type: string;
  id: number;
  label: string;
  link: string;
}

export interface AiProposedAction {
  label: string;
  endpoint: string;
  method: string;
  requires_approval: boolean;
  supplier_id?: number;
}

export interface AiAnswer {
  question: string;
  intent: string;
  mode: AiMode;
  answer: string;
  facts: string[];
  assumptions: string[];
  predictions?: string[];
  optimisation_results?: string[];
  calculated_results?: string[];
  recommendations: string[];
  missing_info: string[];
  learn_more?: { term: string; explanation: string }[];
  citations: AiCitation[];
  references: AiWorkspaceRef[];
  proposed_actions: AiProposedAction[];
  engine: string;
  provider: string;
  model: string;
  used_fallback: boolean;
  fallback_reason: string;
  notice: string;
  conversation_id?: number;
  message_id?: number;
}

export interface AiStatus {
  configured_preference: string;
  active_provider: string;
  external_llm_available: boolean;
  providers: Record<string, { available: boolean; model: string; label: string }>;
  notice: string;
  preferred_ai_mode: AiMode;
  kb_documents_global: number;
  kb_documents_org: number;
  org_usage_count: number;
  suggestions: string[];
}

export interface AiConversationSummary {
  id: number;
  title: string;
  mode: AiMode;
  created_at: string;
  updated_at: string;
}

export interface DocumentFinding {
  id: number;
  asset_name: string;
  asset_type: string;
  algorithm: string;
  key_size: number | null;
  usage: string;
  location: string;
  quantum_vulnerable: boolean;
  certainty: "confirmed" | "possible";
  expired: boolean;
  cert_expires_at: string | null;
  evidence: string;
}

export interface DocumentAnalysisRow {
  id: number;
  supplier_id: number | null;
  supplier_name: string;
  file_name: string;
  file_ext: string;
  file_size_bytes: number;
  file_sha256: string;
  status: "completed" | "failed" | "imported";
  error_message: string;
  summary: string;
  extracted_metadata: Record<string, unknown>;
  findings: DocumentFinding[];
  missing_info: string[];
  recommendations: string[];
  confidence_level: string;
  imported_count: number;
  created_at: string;
}

export interface AiReportType {
  key: string;
  title: string;
  description: string;
}

export interface GeneratedAiReport {
  id: number;
  report_type: string;
  title: string;
  mode: AiMode;
  provider: string;
  data_source: string;
  created_at: string;
  content?: {
    report_type: string;
    title: string;
    organisation: string;
    industry: string;
    generated_at: string;
    report_version: string;
    mode: AiMode;
    provider: string;
    model: string;
    used_fallback: boolean;
    data_source: string;
    methodology: string;
    verified_facts: string[];
    ai_analysis: string;
    assumptions: string[];
    recommendations: string[];
    missing_info: string[];
    limitations: string[];
    citations: AiCitation[];
    tables: { title: string; rows: string[][] }[];
  };
}

export type VoiceLang = "en" | "hi" | "kn";

export interface VoiceLanguageMeta {
  code: VoiceLang;
  label: string;
  native_label: string;
  bcp47: string;
  tts_lang: string;
  description: string;
}

export interface VoiceRouteEntry {
  key: string;
  route: string;
  label: string;
  authorized: boolean;
  permission: string;
}

export interface VoiceStatusResponse {
  languages: VoiceLanguageMeta[];
  preferred_language: VoiceLang;
  preferred_voice_enabled: boolean;
  preferred_ai_mode: AiMode;
  stt_providers: Record<string, { label: string; type: string; available?: boolean; note: string }>;
  tts_providers: Record<string, { label: string; type: string; available?: boolean; note: string }>;
  privacy: { raw_audio_stored: boolean; statement: string };
  authorised_routes: VoiceRouteEntry[];
  suggestions: Record<VoiceLang, string[]>;
  ai_provider_status: AiStatus;
}

export interface VoiceCommandResponse extends AiAnswer {
  command_type: "ai_query" | "navigate" | "sensitive_action" | "unrecognised_navigation";
  transcript: string;
  language: VoiceLang;
  language_auto_detected: boolean;
  spoken_text: string;
  requires_confirmation: boolean;
  channel: "voice" | "text";
  navigation: {
    authorized: boolean;
    route: string | null;
    route_key: string;
    label: string;
    permission: string;
  } | null;
  sensitive_action?: {
    action_type: string;
    summary: string;
    executed: boolean;
  } | null;
}

export interface OnboardingService {
  id: number;
  name: string;
  criticality: number;
  description: string;
  metadata: Record<string, unknown>;
}

export interface OnboardingApplication {
  id: number;
  name: string;
  criticality: number;
  description: string;
  service_ids: number[];
  metadata: {
    purpose?: string;
    business_owner?: string;
    deployment_environment?: string;
    data_sensitivity?: string;
  };
}

export interface OnboardingResponse {
  state: {
    current_step: number;
    completed_steps: number[];
    skipped_steps: number[];
    progress_pct: number;
    step_data: Record<string, unknown>;
    completed_at: string | null;
    onboarding_completed: boolean;
  };
  profile: {
    id: number;
    name: string;
    industry: string;
    industry_key: string;
    industry_label: string;
    size_band: string;
    region: string;
    description: string;
  };
  suggested_services: { name: string; criticality: number }[];
  suggested_applications: { name: string; criticality: number; targets: string[] }[];
  tooltips: Record<string, string>;
  services: OnboardingService[];
  applications: OnboardingApplication[];
  summary: {
    profile_complete: boolean;
    services_count: number;
    applications_count: number;
    crypto_assets_count: number;
    quantum_vulnerable_assets_count: number;
    pending_crypto_discoveries: number;
    suppliers_count: number;
    assessed_suppliers_count: number;
    pending_supplier_discoveries: number;
    evidence_items_count: number;
    evidence_tasks_total: number;
    evidence_tasks_approved: number;
    readiness_assessed: boolean;
    missing_info: string[];
    recommended_actions: string[];
    honest_notice: string;
  };
}

export interface DiscoveredSupplierRow {
  id: number;
  name: string;
  industry: string;
  category: string;
  country: string;
  criticality: number;
  services_provided: string[];
  applications_supported: string[];
  crypto_dependencies: string[];
  data_source: string;
  source_document_id: number | null;
  confidence_score: number;
  confidence_level: string;
  status: "discovered" | "pending_review" | "verified" | "rejected";
  duplicate_of_supplier_id: number | null;
  duplicate_of_name: string;
  linked_supplier_id: number | null;
  reviewer_notes: string;
  created_at: string;
}

export interface CryptoDiscoveryRow {
  id: number;
  supplier_id: number | null;
  supplier_name: string;
  application_entity_id: number | null;
  application_name: string;
  service_entity_id: number | null;
  service_name: string;
  source_type: string;
  source_name: string;
  asset_name: string;
  asset_type: string;
  algorithm: string;
  key_size: number | null;
  usage: string;
  location: string;
  cert_subject: string;
  cert_issuer: string;
  cert_not_before: string | null;
  cert_expires_at: string | null;
  signature_algorithm: string;
  public_key_algorithm: string;
  tls_reference: string;
  classification: "quantum_vulnerable" | "quantum_resistant" | "hybrid" | "symmetric" | "unknown";
  quantum_vulnerable: boolean;
  explanation: string;
  confidence_level: string;
  evidence_snippet: string;
  status: "pending_review" | "approved" | "rejected";
  imported_asset_id: number | null;
  reviewer_notes: string;
  created_at: string;
}

export interface EvidenceTaskRow {
  id: number;
  title: string;
  description: string;
  category: string;
  supplier_id: number | null;
  supplier_name: string;
  application_entity_id: number | null;
  application_name: string;
  related_risk: string;
  required: boolean;
  assigned_owner: string;
  due_date: string | null;
  status: "not_requested" | "requested" | "submitted" | "under_review" | "approved" | "rejected" | "expired";
  evidence_id: number | null;
  document_analysis_id: number | null;
  submitted_at: string | null;
  expires_at: string | null;
  reviewer_notes: string;
  version_history: {
    version: number;
    file_name: string;
    sha256: string;
    uploaded_by: string;
    uploaded_at: string;
    analysis_summary: string;
    findings_count: number;
  }[];
  created_at: string;
}

export interface EarlyWarningAlertRow {
  id: number;
  alert_key: string;
  category: string;
  category_label: string;
  title: string;
  description: string;
  severity: "informational" | "low" | "medium" | "high" | "critical";
  status: "new" | "acknowledged" | "investigating" | "resolved" | "dismissed";
  confidence_level: string;
  affected_asset_name: string;
  supplier_id: number | null;
  supplier_name: string;
  application_entity_id: number | null;
  service_entity_id: number | null;
  supporting_evidence: string;
  missing_info: string;
  recommended_action: string;
  detected_at: string;
  updated_at: string;
  reviewer_notes: string;
}

export interface EarlyWarningsResp {
  alerts: EarlyWarningAlertRow[];
  summary: {
    total: number;
    critical: number;
    high: number;
    new: number;
    categories: Record<string, string>;
    statuses: string[];
  };
}

export interface PropagationPathItem {
  source_id: number;
  source_name: string;
  propagated_score: number;
  hops: number;
  path: { id: number; name: string; entity_type: string }[];
  why: string;
}

export interface PropagationNode {
  node_id: number;
  name: string;
  entity_type: string;
  supplier_id: number | null;
  criticality: number;
  direct_risk: number;
  indirect_risk: number;
  combined_risk: number;
  risk_category: "critical" | "high" | "medium" | "low";
  propagated_from: PropagationPathItem[];
  downstream_impacted_count: number;
  downstream_nodes: { id: number; name: string; entity_type: string; hops: number }[];
  mitigation_actions: string[];
}

export interface PropagationResponse {
  nodes: PropagationNode[];
  summary: {
    total_evaluated: number;
    direct_high_or_critical: number;
    indirect_high_or_critical: number;
    max_depth: number;
    attenuation: number;
  };
  disclaimer: string;
}

export interface ForecastItem {
  key: string;
  title: string;
  prediction: string;
  current_value: number | null;
  projected_value: number | null;
  horizon: string;
  sufficient_data: boolean;
  supporting_data: string;
  methodology: string;
  confidence_level: string;
  assumptions: string[];
  limitations: string[];
  recommended_action: string;
}

export interface ForecastResponse {
  prediction_id?: number;
  generated_at?: string;
  horizon_months: number;
  sufficient_data: boolean;
  snapshot_count: number;
  confidence_level: string;
  methodology: string;
  summary: string;
  required_data?: string;
  series: { date: string; avg_risk: number; avg_confidence: number; readiness_pct?: number; migration_progress?: number; vulnerable_assets: number }[];
  projected_point?: { date_label: string; avg_risk: number; avg_confidence: number; migration_progress: number; vulnerable_assets: number; horizon_months: number };
  forecasts: ForecastItem[];
  assumptions: string[];
  limitations: string[];
}

export interface SavedSimulationRow {
  id: number;
  name: string;
  description: string;
  changes: Record<string, unknown>[];
  baseline_summary: { avg_risk: number; open_vulnerable_assets: number; critical_downstream_services: number; migration: { residual_risk_pct: number } };
  simulated_summary: { avg_risk: number; open_vulnerable_assets: number; critical_downstream_services: number; migration: { residual_risk_pct: number } };
  delta_summary: { avg_risk_delta: number; open_vulnerable_delta: number; residual_risk_delta: number; affected_supplier_count: number; disrupted_service_count: number };
  notes: string[];
  created_at: string;
  updated_at: string;
}

export interface DigitalTwinLayerNode {
  entity_id: number;
  name: string;
  entity_type: string;
  criticality: number;
  supplier_id: number | null;
  direct_risk: number;
  indirect_risk: number;
  combined_risk: number;
  risk_category: string;
  confidence_level: string;
  industry: string;
  propagated_paths: string[][];
}

export interface DigitalTwinResponse {
  organisation: string;
  industry: string;
  is_demo: boolean;
  generated_at: string;
  summary: {
    avg_risk: number;
    avg_confidence: number;
    readiness_pct: number;
    suppliers_total: number;
    services_total: number;
    applications_total: number;
    crypto_assets_total: number;
    vulnerable_crypto_open: number;
    pqc_ready_assets: number;
    evidence_completion_pct: number;
    open_early_warnings: number;
  };
  layers: {
    business_service: DigitalTwinLayerNode[];
    application: DigitalTwinLayerNode[];
    supplier: DigitalTwinLayerNode[];
    infrastructure: DigitalTwinLayerNode[];
  };
  edges: { id: number; source: number; target: number; relationship_type: string; criticality: number; strength: number }[];
  algorithms: { algorithm: string; count: number; quantum_vulnerable: boolean }[];
  high_risk_paths: { target_node_id: number; target_name: string; target_type: string; source_name: string; propagated_risk: number; path_names: string[] }[];
  early_warnings: EarlyWarningAlertRow[];
  forecast: ForecastResponse;
  saved_scenarios: { id: number; name: string; description: string; updated_at: string }[];
  simulation_overlay: {
    scenario_id: number;
    name: string;
    description: string;
    baseline: Record<string, unknown>;
    simulated: Record<string, unknown>;
    supplier_deltas: { supplier_id: number; name: string; baseline: number; simulated: number; delta: number }[];
    disrupted_services: string[];
    notes: string[];
    is_simulated: boolean;
    disclaimer: string;
  } | null;
  disclaimer: string;
}

export interface PriorityFactorItem {
  factor: string;
  label: string;
  weight_pct: number;
  raw_score: number;
  points: number;
}

export interface MigrationRecommendationRow {
  id: number;
  rec_key: string;
  asset_id: number | null;
  discovery_id: number | null;
  supplier_id: number | null;
  supplier_name: string;
  application_entity_id: number | null;
  application_name: string;
  asset_name: string;
  current_algorithm: string;
  key_size: number | null;
  usage: string;
  purpose_class: string;
  recommended_target: string;
  target_standard: string;
  approved_production_config: string;
  priority_tier: "critical" | "high" | "medium" | "low";
  priority_score: number;
  priority_override: string | null;
  effective_priority: "critical" | "high" | "medium" | "low";
  override_justification: string;
  workflow_status: "not_started" | "assessment" | "planned" | "in_progress" | "testing" | "completed" | "blocked";
  owner: string;
  deadline_date: string | null;
  estimated_effort_hours: number;
  estimated_cost: number;
  required_resources: string[];
  dependencies: string[];
  compatibility_notes: string;
  validation_requirements: string;
  rollback_considerations: string;
  completion_criteria: string;
  implementation_notes: string;
  priority_breakdown: {
    factors?: PriorityFactorItem[];
    top_driver?: string;
    observed_risk?: string;
    calculated_risk?: string;
    assumed_info?: string;
    missing_info?: string[];
    delay_consequence?: string;
    affected_services?: string[];
    involved_suppliers?: string[];
    next_step?: string;
  };
  approved_by: number | null;
  approved_at: string | null;
  updated_at: string;
}

export interface OptimisationRunRow {
  id: number;
  name: string;
  objective_mode: string;
  constraints_input: Record<string, unknown>;
  solver_name: string;
  solver_status: "optimal" | "feasible" | "infeasible" | "unbounded" | "time_limit" | "unavailable";
  solver_message: string;
  solve_time_ms: number;
  objective_value: number | null;
  selected_rec_ids: number[];
  schedule: {
    recommendation_id: number;
    asset_name: string;
    supplier_name: string;
    recommended_target: string;
    priority_tier: string;
    month: number;
    cost: number;
    effort_hours: number;
    risk_score: number;
    critical: boolean;
    depends_on_ids: number[];
  }[];
  summary: {
    total_cost?: number;
    total_effort_hours?: number;
    total_months?: number;
    horizon_months?: number;
    selected_count?: number;
    total_candidates?: number;
    expected_risk_reduction?: number;
    expected_risk_reduction_pct?: number;
    critical_migrated?: number;
    critical_total?: number;
    budget_limit?: number | null;
    budget_utilisation_pct?: number;
    resource_utilisation_pct?: number;
    constraints_satisfied?: boolean;
    infeasibility_conflicts?: string[];
    mathematical_model?: { objective: string; decision_variables: string; constraints: string[] };
  };
  created_at: string;
}

export interface BudgetSimulateResponse {
  scenario_type: string;
  label: string;
  currency: string;
  assumptions: Record<string, number | string>;
  categories: Record<string, number>;
  subtotal: number;
  contingency: number;
  total_estimated_cost: number;
  total_available_budget: number;
  remaining_budget: number;
  cost_overrun: number;
  budget_utilisation_pct: number;
  cost_per_application: number;
  cost_per_asset: number;
  estimated_completion_months: number;
  monthly_trajectory: { month: number; monthly_spend: number; cumulative_spend: number; estimated_risk_reduction_pct: number }[];
  estimate_disclaimer: string;
}

export interface BudgetScenarioRow {
  id: number;
  name: string;
  scenario_type: string;
  currency: string;
  assumptions: Record<string, number | string>;
  breakdown: BudgetSimulateResponse;
  total_cost: number;
  budget_utilisation_pct: number;
  created_at: string;
  updated_at: string;
}

export interface CopilotDashboardResp {
  organisation: string;
  is_demo: boolean;
  summary: {
    total_crypto_assets: number;
    assets_requiring_migration: number;
    assets_already_migrated: number;
    completion_pct: number;
    estimated_total_cost: number;
    available_budget: number;
    critical_blockers: number;
    overdue_count: number;
  };
  stage_counts: Record<string, number>;
  top_priorities: MigrationRecommendationRow[];
  blocked_items: MigrationRecommendationRow[];
  overdue_items: MigrationRecommendationRow[];
  latest_optimisation: OptimisationRunRow | null;
  latest_budget: BudgetScenarioRow | null;
}

// ---------------------------------------------------------------------------
// Phase 8: Governance, Compliance, Collaboration, SLAs & Webhooks
// ---------------------------------------------------------------------------
export interface CollabRequestRow {
  id: number;
  supplier_id: number;
  supplier_name: string;
  title: string;
  description: string;
  request_type: string;
  status: string;
  due_date: string | null;
  overdue: boolean;
  submitted_at: string | null;
  supplier_payload: {
    supported_algorithms?: string[];
    migration_timeline?: string;
    crypto_inventory_notes?: string;
    notes?: string;
  };
  evidence_id: number | null;
  attestation_id: number | null;
  reviewer_notes: string;
  reviewed_by: number | null;
  reviewed_at: string | null;
  updated_at: string;
}

export interface AttestationLedgerRow {
  id: number;
  supplier_id: number;
  supplier_name: string;
  scope: string;
  algorithm: string;
  valid: boolean;
  revoked: boolean;
  signature_valid?: boolean;
  reason?: string;
  issued_at: string;
  expires_at: string | null;
  revoked_at: string | null;
  trust_level: "self_declared" | "evidence_supported" | "independently_verified";
  claim_category: string;
  disclosed_claims?: Record<string, unknown>;
  disclosed_claim_keys: string[];
  verification_history: { timestamp: string; actor: string; event: string; [k: string]: unknown }[];
  zkp_disclaimer: string;
}

export interface ExecutiveDecisionRow {
  id: number;
  title: string;
  problem_statement: string;
  business_justification: string;
  supporting_evidence: Record<string, unknown>[];
  proposed_actions: string[];
  owner: string;
  deadline_date: string | null;
  status: string;
  decision_notes: string;
  approved_by: number | null;
  approved_at: string | null;
  history: { timestamp: string; actor: string; event: string; notes?: string }[];
  updated_at: string;
}

export interface DecisionCentreResp {
  executive_view: Record<string, number | string | null>;
  technical_view: Record<string, number>;
  decisions: ExecutiveDecisionRow[];
}

export interface ScorecardResp {
  overall_score: number;
  status_label: string;
  data_completeness_pct: number;
  confidence_level: string;
  weights: Record<string, number>;
  dimensions: {
    key: string;
    label: string;
    weight_pct: number;
    score: number;
    has_data: boolean;
    weighted_contribution: number;
    rationale: string;
    missing_hint: string;
  }[];
  missing_info: string[];
  methodology: string;
  history: { id: number; overall_score: number; status_label: string; data_completeness_pct: number; confidence_level: string; created_at: string }[];
  delta_vs_latest_snapshot: number | null;
}

export interface AuditLogRow {
  id: number;
  action: string;
  user_email: string;
  entity_type: string;
  entity_id: string;
  details: Record<string, unknown>;
  ip: string;
  result: string;
  correlation_id: string;
  prev_hash: string;
  entry_hash: string;
  created_at: string;
}

export interface AuditVerifyResp {
  total_records: number;
  chained_records: number;
  chain_valid: boolean;
  broken_at_id: number | null;
  latest_hash?: string;
  note: string;
}

export interface ComplianceControlRow {
  id: number;
  framework: string;
  framework_version: string;
  source_url: string;
  requirement_id: string;
  title: string;
  description: string;
  applicability: string;
  status: string;
  supporting_evidence_ids: number[];
  verification_status: string;
  owner: string;
  last_assessed_at: string | null;
  next_review_date: string | null;
  gap_summary: string;
  remediation_note: string;
}

export interface ComplianceDashboardResp {
  frameworks: { framework: string; version: string; source_url: string; total: number; implemented: number; partial: number; gaps: number }[];
  controls: ComplianceControlRow[];
  summary: Record<string, number>;
  disclaimer: string;
}

export interface KnowledgeCentreResp {
  mode: AiMode;
  topics: { id: string; title: string; category: string; beginner: string; analyst: string; executive: string; source: string }[];
  faqs: { q: string; a: string }[];
  authoritative_kb: { chunk_id: number; document_id: number; title: string; publisher: string; publication_date: string; version: string; source_url: string; section: string; excerpt: string }[];
}

export interface AlternativeSupplierResp {
  factors_catalog: Record<string, { default_weight: number; description: string }>;
  entries: {
    id: number;
    candidate_name: string;
    linked_supplier_id: number | null;
    source_label: string;
    weights_used: Record<string, number>;
    factors: Record<string, number>;
    total_score: number;
    missing_info: string[];
    shortlisted: boolean;
    notes: string;
    updated_at: string;
  }[];
  workspace_suppliers: { supplier_id: number; name: string; category: string; risk_score: number | null; confidence_level: string }[];
  notice: string;
}

export interface CertificateWatchboardResp {
  monitoring_mode: string;
  disclaimer: string;
  summary: Record<string, number>;
  certificates: {
    asset_id: number;
    asset_name: string;
    algorithm: string;
    key_size: number | null;
    supplier_id: number;
    supplier_name: string;
    application_name: string;
    cert_issuer: string;
    cert_expires_at: string | null;
    days_remaining: number | null;
    quantum_vulnerable: boolean;
    migration_status: string;
    recommended_target: string;
    conditions: string[];
  }[];
}

export interface ConcentrationHeatboardResp {
  summary: {
    total_bottlenecks: number;
    spof_suppliers: number;
    single_supplier_apps: number;
    top_vulnerable_algorithms: { algorithm: string; open_assets: number }[];
  };
  bottlenecks: {
    supplier_id: number;
    name: string;
    category: string;
    tier: number;
    criticality: number;
    concentration_score: number;
    affected_applications_count: number;
    affected_services_count: number;
    spof_services: string[];
    is_spof: boolean;
    direct_risk: number;
    indirect_risk: number;
    dependency_origin: string;
    suggested_mitigation: string;
  }[];
  single_supplier_applications: { application_entity_id: number; application_name: string; sole_supplier: string }[];
  ca_concentration: { ca_name: string; downstream_services: number }[];
  methodology: string;
}

export interface WebhooksResp {
  connectors: {
    id: number;
    name: string;
    url: string;
    has_secret: boolean;
    event_subscriptions: string[];
    min_severity: string;
    recipient_emails: string[];
    enabled: boolean;
    confirmed_active: boolean;
    max_retries: number;
    timeout_seconds: number;
    updated_at: string;
  }[];
  deliveries: {
    id: number;
    connector_id: number;
    event_type: string;
    severity: string;
    payload_summary: Record<string, unknown>;
    signature_header: string;
    attempt_count: number;
    status: string;
    http_status: number | null;
    error_message: string;
    created_at: string;
  }[];
  notice: string;
}

export interface ProcurementClausesResp {
  categories: Record<string, string>;
  items: {
    id: number;
    title: string;
    industry_key: string;
    supplier_type: string;
    clause_category: string;
    standards: string[];
    migration_expectations: string;
    purpose: string;
    draft_text: string;
    assumptions: string[];
    negotiation_notes: string[];
    missing_info: string[];
    status: string;
    approved_by: number | null;
    approved_at: string | null;
    updated_at: string;
  }[];
  legal_disclaimer: string;
}

export interface SlaTaskRow {
  id: number;
  title: string;
  source_type: string;
  source_id: string;
  supplier_id: number | null;
  supplier_name: string;
  priority: string;
  owner: string;
  due_date: string | null;
  days_remaining: number | null;
  overdue: boolean;
  escalation_level: number;
  status: string;
  remediation_notes: string;
  closure_evidence: string;
  verified_by: number | null;
  resolved_at: string | null;
  audit_history: { timestamp: string; actor: string; event: string; [k: string]: unknown }[];
  updated_at: string;
}

export interface SlasResp {
  items: SlaTaskRow[];
  summary: Record<string, number>;
  verification_rule: string;
}
