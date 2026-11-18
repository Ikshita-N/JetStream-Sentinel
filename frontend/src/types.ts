// Mirrors backend/app/schemas.py and API payloads. Keep aligned.
export type CaseState =
  | "NO_IMMEDIATE_CONCERN"
  | "NEEDS_CONTEXT"
  | "POTENTIAL_POLICY_VIOLATION"
  | "HIGH_PRIORITY_REVIEW"
  | "INSUFFICIENT_EVIDENCE";
export type Severity = "NONE" | "LOW" | "MEDIUM" | "HIGH";
export type ReviewDecision = "CONFIRM_CONCERN" | "DISMISS_CONCERN" | "REQUEST_MORE_INFO" | "ADD_NOTE";

export interface EmailSummary {
  email_id: string;
  sender_pseudonym: string;
  sender_masked: string;
  subject_masked: string;
  timestamp: string;
  department: string | null;
  status: string;
  source: string;
  investigation_id: string | null;
  risk_score: number | null;
  categories: string[];
  case_state: CaseState | null;
  max_severity: Severity | null;
  priority_score: number | null;
  review_status: string | null;
  agents_invoked: string[];
  injection_flags: string[];
}

export interface Evidence {
  text: string;
  start: number;
  end: number;
  reason: string;
  evidence_type: "DIRECT" | "CIRCUMSTANTIAL";
}

export interface ConsolidatedEvidence extends Evidence {
  agents: string[];
  reasons: string[];
}

export interface AgentFinding {
  email_id: string;
  agent: string;
  suspected_violation: string;
  finding: "POTENTIAL_CONCERN" | "NEEDS_CONTEXT" | "NO_CONCERN" | "ABSTAIN";
  confidence: number;
  severity: Severity;
  evidence: Evidence[];
  alternative_explanations: string[];
  missing_context: string[];
  policy_references: string[];
  recommendation: string;
  rationale: string;
  abstained: boolean;
}

export interface AgentRun {
  agent: string;
  status: "COMPLETED" | "FAILED" | "TIMEOUT";
  finding: AgentFinding | null;
  rejected_evidence: Record<string, unknown>[];
  validation_notes: string[];
  attempts: number;
  error: string | null;
  latency_ms: number;
  model: string;
  prompt_version: string;
}

export interface Invocation {
  stage: string;
  agent: string | null;
  tier: "SLM" | "LLM";
  mode: string;
  provider: string;
  model: string;
  prompt_version: string;
  input_tokens: number;
  output_tokens: number;
  usage_source: string;
  cost_usd: number;
  latency_ms: number;
  attempt: number;
  success: boolean;
  error: string | null;
}

export interface PipelineEvent {
  id?: number;
  investigation_id?: string | null;
  email_id?: string | null;
  stage: string;
  event_type: string;
  status: "OK" | "WARN" | "ERROR" | "RETRY";
  detail: Record<string, unknown>;
  duration_ms: number | null;
  timestamp: string;
}

export interface Screening {
  status: string;
  output: {
    email_id: string;
    requires_investigation: boolean;
    risk_score: number;
    categories: { category: string; confidence: number }[];
    reason: string;
    uncertain: boolean;
  } | null;
  calibrated_categories: { category: string; raw_confidence: number; score: number }[];
  score_type: { name: string; calibrated: boolean; score_label: string };
  model: string;
  mode: string;
  prompt_version: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  attempts: number;
  error: string | null;
}

export interface Routing {
  decision: "INVESTIGATE" | "HUMAN_REVIEW" | "RETAIN_LOW_RISK" | "QA_SAMPLE";
  risk_band: string;
  agents: string[];
  general_review: boolean;
  qa_sampled: boolean;
  rules_applied: string[];
  reasons: string[];
  skipped_categories: { category: string; score: number; reason: string }[];
  thresholds: Record<string, number>;
}

export interface Investigation {
  investigation_id: string;
  email_id: string;
  mode: string;
  status: string;
  screening: Screening | null;
  routing: Routing | null;
  case_state: CaseState | null;
  priority_score: number;
  priority_breakdown: {
    components?: Record<string, number>;
    inputs?: Record<string, unknown>;
    weights?: Record<string, number>;
    formula?: string;
    note?: string;
  };
  summary: string;
  recommendation: string;
  disagreements: { type: string; agent?: string; detail: string }[];
  consolidated_evidence: ConsolidatedEvidence[];
  max_severity: Severity;
  categories: string[];
  review_status: string;
  total_latency_ms: number;
  error: string | null;
  created_at: string;
  completed_at: string | null;
  agent_runs: AgentRun[];
  model_invocations: Invocation[];
  reviews: { reviewer: string; decision: string; notes: string; created_at: string }[];
  events: PipelineEvent[];
}

export interface EmailDetail {
  email_id: string;
  sender_pseudonym: string;
  sender_masked: string;
  recipients_masked: string[];
  subject_masked: string;
  body_masked: string;
  timestamp: string;
  thread_id: string | null;
  department: string | null;
  status: string;
  source: string;
  pii_entity_counts: Record<string, number>;
  privacy_gate_passed: boolean;
  injection_flags: string[];
  has_ground_truth: boolean;
  ground_truth_label: string | null;
  scenario: string | null;
  latest_investigation_id: string | null;
  investigation_history: { investigation_id: string; created_at: string; case_state: string | null }[];
  investigation: Investigation | null;
}

export interface DashboardMetrics {
  mode: "MOCK" | "LIVE";
  total_emails: number;
  processed: number;
  pending_processing: number;
  filtered_by_slm: number;
  qa_sampled: number;
  escalated_to_agents: number;
  routed_to_human_review_only: number;
  potential_policy_violations: number;
  high_priority: number;
  awaiting_review: number;
  reviewed: number;
  review_decisions: Record<string, number>;
  avg_processing_latency_ms: number | null;
  avg_stage_latency_ms: Record<string, number>;
  estimated_cost_usd: number;
  baseline_cost_usd: number;
  cost_reduction_pct: number | null;
  cost_basis: string;
  bypass_pct: number | null;
  case_states: Record<string, number>;
  routing_decisions: Record<string, number>;
  review_status: Record<string, number>;
  severity_distribution: Record<string, number>;
  category_distribution: Record<string, number>;
  risk_histogram: { bucket: string; count: number }[];
  daily_volume: { date: string; processed: number; escalated: number; concerns: number }[];
  pii_entities_masked: number;
  failed_investigations: number;
  partial_investigations: number;
}

export interface TierAgg {
  invocations: number;
  successful: number;
  failed_attempts: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  avg_latency_ms: number | null;
  usage_sources: Record<string, number>;
  models: string[];
}

export interface CostSummary {
  mode: string;
  pricing: {
    slm: { model: string; input_per_m: number; output_per_m: number };
    llm: { model: string; input_per_m: number; output_per_m: number };
    note: string;
  };
  optimized: {
    label: string;
    cost_basis: string;
    emails: number;
    slm: TierAgg;
    llm_agents: TierAgg;
    per_agent: Record<string, TierAgg>;
    total_cost_usd: number;
    cost_per_email_usd: number | null;
  };
  baseline: {
    label: string;
    cost_basis: string;
    emails: number;
    llm_invocations: number;
    input_tokens: number;
    output_tokens: number;
    assumptions: Record<string, number>;
    total_cost_usd: number;
    cost_per_email_usd: number | null;
  };
  comparison: {
    cost_reduction_pct: number | null;
    formula: string;
    emails_bypassing_llm: number;
    bypass_pct: number | null;
    llm_invocations_avoided: number;
    caveat: string;
  };
  all_time_including_reruns: { invocations: number; cost_usd: number };
}

export interface BinaryMetrics {
  definition: string;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  confusion_matrix: { tp: number; fp: number; fn: number; tn: number };
  false_negative_rate: number | null;
  false_positive_rate: number | null;
  predicted_positive_rate: number;
  false_negative_ids: string[];
  false_positive_ids: string[];
}

export interface EvaluationReport {
  available: boolean;
  reason?: string;
  mode: string;
  n: number;
  label_distribution: Record<string, number>;
  screening_stage: BinaryMetrics;
  case_stage: BinaryMetrics;
  per_category_screening: Record<string, { precision: number | null; recall: number | null; f1: number | null; support: number }>;
  avg_latency_ms: number | null;
  avg_cost_usd_per_email: number;
  caveat: string;
}

export interface SystemInfo {
  mode: "MOCK" | "LIVE";
  mode_note: string;
  slm: { provider: string; model: string; base_url: string | null; configured_live_model: string };
  llm: { provider: string; model: string; base_url: string | null; configured_live_model: string };
  credentials: { slm_key_set: boolean; llm_key_set: boolean };
  thresholds: { high: number; medium: number; category: number; qa_sample_rate: number; uncertain_band: number[] };
  calibration: { name: string; calibrated: boolean; score_label: string };
  pii: { presidio: string; vault: string };
  routing_table: Record<string, string>;
  agents: { name: string; mission: string; categories: string[]; policy_criteria: Record<string, string>; prompt_version: string }[];
  access_control: string;
}

export interface IngestResponse {
  email_id: string;
  status: string;
  investigation_id: string | null;
  case_state: CaseState | null;
  pii_entity_counts: Record<string, number>;
  masked_preview: {
    sender?: string;
    recipients?: string[];
    subject?: string;
    body?: string;
    privacy_gate_passed?: boolean;
    injection_flags?: string[];
  };
}

export interface BatchResponse {
  ingested: number;
  processed: number;
  failed: number;
  results: IngestResponse[];
  errors: Record<string, string>[];
}
