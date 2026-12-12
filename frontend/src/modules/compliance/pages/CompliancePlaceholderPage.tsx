import { ModulePlaceholderCard } from "@/shared/components/ModulePlaceholderCard";

export function CompliancePlaceholderPage() {
  return (
    <ModulePlaceholderCard
      title="Compliance Module"
      scopeBadge="Planned Placeholder"
      description="Route foundation for REVIEW_REQUIRED triage, UNMAPPED_GAP audit inspection, and human link reviews. No compliance workflows are implemented in Scope 5.1."
      plannedEndpoint="GET /impact-runs/{run_id}/views/compliance · POST /reviews/links"
    />
  );
}
