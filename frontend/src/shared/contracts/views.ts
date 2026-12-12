import type { ModuleName } from "./common";
import type {
  ArtworkRef,
  DeclaredVsComputed,
  ExcludedLink,
  ImpactFinding,
  StatusBasisEntry,
} from "./impactRun";

interface ModuleViewBase {
  run_id: string;
  eco_ref: string;
  manifest_id: string;
  module: ModuleName;
  synthetic: boolean;
  disclaimer: string;
}

export interface AuthoringTarget {
  finding_id: string;
  classification: "MUST_CHANGE" | "REVIEW_REQUIRED";
  element: string;
  derivation_type: string | null;
  proposed_content: string | null;
  label_revisions: string[];
}

export interface AuthoringView extends ModuleViewBase {
  module: "authoring";
  targets: AuthoringTarget[];
}

export interface ComplianceView extends ModuleViewBase {
  module: "compliance";
  review_required: ImpactFinding[];
  unmapped_gaps: ImpactFinding[];
  excluded_links: ExcludedLink[];
  status_basis: StatusBasisEntry[];
}

export interface TranslationView extends ModuleViewBase {
  module: "translation";
  affected_configurations: string[];
  languages: string[];
  unmapped_gaps: ImpactFinding[];
  info_notes: string[];
}

export interface ArtworkMustChangeElement {
  finding_id: string;
  element: string;
  proposed_content: string | null;
  packaging: string[];
}

export interface ArtworkView extends ModuleViewBase {
  module: "artwork";
  artwork_revisions: ArtworkRef[];
  must_change_elements: ArtworkMustChangeElement[];
}

export interface WorkflowView extends ModuleViewBase {
  module: "workflow";
  eco_content_hash: string;
  total_findings: number;
  decided_findings: number;
  pending_findings: string[];
  declared_vs_computed: DeclaredVsComputed;
  ready_for_ccb_approval: boolean;
}

export type ModuleView = AuthoringView | ComplianceView | TranslationView | ArtworkView | WorkflowView;
