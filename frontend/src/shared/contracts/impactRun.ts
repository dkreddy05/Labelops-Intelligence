import type { Classification, ReviewStatusBasis } from "./common";

export interface ValidatedChangeEvent {
  eco_ref: string;
  eco_content_hash: string;
  manifest_id: string;
}

export interface StatusBasisEntry {
  evidence_ref: string;
  document_status: string;
  effective_status: string;
  basis: ReviewStatusBasis;
  review_id: number | null;
}

export interface ChangeLineSummary {
  change_line: string;
  parameter: string;
  old_value: unknown;
  new_value: unknown;
  resolved_variant_keys: string[];
  evidence_ref: string;
}

export interface TraceRowInfo {
  row: string;
  requirement: string;
  market: string;
  status_at_release: string;
  effective_status: string;
  status_basis: ReviewStatusBasis;
  source_status: string;
  source: string;
  evidence_ref: string;
}

export interface ArtworkRef {
  revision: string;
  artwork_id: string;
  artwork_revision: string;
}

export interface ImpactFinding {
  finding_id: string;
  classification: Classification;
  subject_key: string;
  subject_label: string;
  link_key: string | null;
  evidence_ref: string;
  derivation_type: string | null;
  effective_status: string | null;
  status_basis: ReviewStatusBasis | null;
  proposed_content: string | null;
  label_revisions: string[];
  artwork_refs: ArtworkRef[];
  configurations: string[];
  markets: string[];
  languages: string[];
  packaging: string[];
  trace_rows: TraceRowInfo[];
  trace_warnings: string[];
  unconfigured_applicable_markets: string[];
  non_applicable_config_markets: string[];
  evidence_path: string[];
}

export interface ExcludedLink {
  link_key: string;
  element: string;
  evidence_ref: string;
  status_at_release: string;
  effective_status: string;
  status_basis: ReviewStatusBasis;
  origin: string;
  rationale: string | null;
}

export interface DeclaredVsComputed {
  declared_elements: string[];
  computed_elements: string[];
  matched: string[];
  declared_only: string[];
  computed_additional: string[];
}

export interface ValidationSummary {
  freeze_gaps: string[];
  runtime_gaps: string[];
  in_scope_gaps: string[];
  out_of_scope_gaps: string[];
  info_notes: string[];
}

export interface ImpactRun {
  run_id: string;
  created_at: string;
  manifest_id: string;
  eco_ref: string;
  eco_content_hash: string;
  build_id: string;
  graph_checksum: string;
  src_rules_version: string;
  impact_rules_version: string;
  status_high_water_mark: number;
  status_basis: StatusBasisEntry[];
  change_lines: ChangeLineSummary[];
  findings: ImpactFinding[];
  excluded_links: ExcludedLink[];
  declared_vs_computed: DeclaredVsComputed;
  validation_summary: ValidationSummary;
  scope_keys: string[];
  synthetic: boolean;
  disclaimer: string;
}
