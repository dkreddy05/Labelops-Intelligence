import type {
  CcbDecisionType,
  EcoState,
  EffectiveStatus,
  FindingDecisionType,
} from "./common";
import type { ChangeLineSummary } from "./impactRun";

export interface HealthResponse {
  status: string;
}

export interface ReadinessChecks {
  postgres: "ok" | "unavailable";
  neo4j: "ok" | "unavailable";
}

export interface ReadinessReadyResponse {
  status: "ready";
  ready: true;
  checks: ReadinessChecks;
}

export interface ReadinessUnavailableResponse {
  status: "unavailable";
  ready: false;
  checks?: ReadinessChecks;
}

export interface ReadinessShuttingDownResponse {
  status: "shutting_down";
  ready: false;
  shutdown_timed_out?: boolean;
}

export type ReadinessResponse =
  | ReadinessReadyResponse
  | ReadinessUnavailableResponse
  | ReadinessShuttingDownResponse;

export interface ValidationFindingItem {
  rule: string;
  severity: "ERROR" | "GAP" | "INFO";
  subject: string;
  message: string;
  gap_id?: string | null;
}

export interface ValidateSourceDocsResponse {
  valid: boolean;
  parse_findings?: ValidationFindingItem[];
  ruleset_version?: string;
  errors?: number;
  gaps?: number;
  infos?: number;
  findings?: ValidationFindingItem[];
}

export interface FreezeManifestRequest {
  frozen_by: string;
  frozen_by_role?: string | null;
}

export interface ManifestEntry {
  doc_ref: string;
  doc_id: string;
  revision: string;
  doc_type: string;
  path: string;
  sha256: string;
  status_at_freeze: string;
}

export interface Manifest {
  manifest_id: string;
  ruleset_version: string;
  entries: ManifestEntry[];
  frozen_at: string;
  frozen_by: string;
  synthetic: boolean;
  synthetic_notice: string;
}

export interface BuildGraphRequest {
  manifest_id: string;
}

export interface GraphBuildResponse {
  build_id: string;
  manifest_id: string;
  checksum: string | null;
  node_count: number | null;
  rel_count: number | null;
  outcome: "LOADED" | "ALREADY_COMPLETE";
}

export interface CandidateTraceRow {
  row: string;
  requirement: string;
  market: string;
  status_at_release: string;
  source_status: string;
  source: string;
  evidence_ref: string;
}

export interface CandidateItem {
  element: string;
  name: string;
  link_key: string;
  evidence_ref: string;
  derivation_type: string;
  status_at_release: string;
  origin: string;
  proposed_content: string | null;
  label_revisions: string[];
  configurations: string[];
  markets: string[];
  languages: string[];
  packaging: string[];
  trace_rows: CandidateTraceRow[];
}

export interface CandidateExcludedLink {
  link_key: string;
  element: string;
  evidence_ref: string;
  status_at_release: string;
  origin: string;
  rationale: string | null;
}

export interface CandidatesResponse {
  eco: string;
  build_id: string;
  notice: string;
  status_basis: string;
  change_lines: ChangeLineSummary[];
  candidates: CandidateItem[];
  excluded_links: CandidateExcludedLink[];
  gaps_in_scope: string[];
  scope_keys: string[];
}

export interface GraphGapItem {
  gap_id: string;
  rule: string;
  subject: string;
  subject_keys: string[];
}

export interface GapsResponse {
  build_id: string;
  gaps: GraphGapItem[];
}

export interface LinkReviewRequest {
  evidence_ref: string;
  doc_ref: string;
  previous_status: EffectiveStatus;
  new_status: EffectiveStatus;
  reviewer_id: string;
  reviewer_role: string;
  rationale: string;
  manifest_id?: string | null;
}

export interface LinkReviewResponse {
  review_id: number;
  evidence_ref: string;
  new_status: string;
}

export interface FindingDecisionRequest {
  finding_id: string;
  decision: FindingDecisionType;
  decided_by_id: string;
  decided_by_role: string;
  rationale: string;
}

export interface FindingDecisionResponse {
  decision_id: number;
  run_id: string;
  finding_id: string;
}

export interface CcbDecisionRequest {
  run_id: string;
  decision: CcbDecisionType;
  decided_by_id: string;
  decided_by_role: string;
  rationale: string;
}

export interface CcbDecisionResponse {
  decision_id: number;
  eco_ref: string;
  decision: string;
}

export interface EcoTransitionRequest {
  to_state: EcoState;
  actor_id: string;
  actor_role: string;
  rationale: string;
  ccb_decision_id?: number | null;
  run_id?: string | null;
  manifest_id?: string | null;
  implemented_ps_ref?: string | null;
}

export interface EcoTransitionResponse {
  transition_id: number;
  eco_ref: string;
  to_state: string;
}
