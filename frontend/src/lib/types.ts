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
