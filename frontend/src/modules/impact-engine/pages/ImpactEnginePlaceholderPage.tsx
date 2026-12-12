import { AsyncStatePanel } from "@/shared/components/AsyncStatePanel";
import { ClassificationBadge } from "@/shared/components/ClassificationBadge";
import { ModulePlaceholderCard } from "@/shared/components/ModulePlaceholderCard";
import { SourceStatusBadge } from "@/shared/components/SourceStatusBadge";
import { VerificationBadge } from "@/shared/components/VerificationBadge";

export function ImpactEnginePlaceholderPage() {
  return (
    <div className="space-y-6">
      <ModulePlaceholderCard
        title="Impact Engine Workspace"
        scopeBadge="Scope 5.1 Foundation"
        description="Deterministic source validation, manifest freeze, Neo4j graph build reconciliation, and immutable ImpactRun execution will be wired here in Scope 5.2."
        plannedEndpoint="POST /source-docs/validate · POST /manifests/freeze · POST /graph/builds · POST /impact-runs · GET /impact-runs/{run_id}"
      />

      <section
        aria-label="Domain Classification Legend"
        className="rounded-lg border border-slate-200 bg-white p-5"
      >
        <h3 className="text-sm font-semibold text-slate-900">
          Non-Color-Encoded Governance & Classification Badges Ready
        </h3>
        <div className="mt-3 flex flex-wrap gap-2.5">
          <ClassificationBadge classification="MUST_CHANGE" />
          <ClassificationBadge classification="REVIEW_REQUIRED" />
          <ClassificationBadge classification="UNMAPPED_GAP" />
          <VerificationBadge effectiveStatus="VERIFIED" statusBasis="DOCUMENT" />
          <VerificationBadge effectiveStatus="UNVERIFIED" origin="AI_SUGGESTED" statusBasis="REVIEW" />
          <SourceStatusBadge sourceStatus="SYNTHETIC_PLACEHOLDER" />
          <SourceStatusBadge sourceStatus="CONFIRMED" />
        </div>
      </section>

      <AsyncStatePanel
        isEmpty
        emptyTitle="No Impact Run loaded yet"
        emptyDescription="Interactive run triggering and immutable report inspection will begin in Scope 5.2."
      />
    </div>
  );
}
