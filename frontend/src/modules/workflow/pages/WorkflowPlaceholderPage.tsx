import { ModulePlaceholderCard } from "@/shared/components/ModulePlaceholderCard";

export function WorkflowPlaceholderPage() {
  return (
    <ModulePlaceholderCard
      title="Workflow & Human Gates Module"
      scopeBadge="Planned Placeholder"
      description="Route foundation for ECO lifecycle progression, W-02 finding decision gates, CCB approvals, and W-05 implementation gates. No workflow mutations are implemented in Scope 5.1."
      plannedEndpoint="GET /impact-runs/{run_id}/views/workflow · POST /impact-runs/{run_id}/decisions · POST /ecos/{eco_ref}/ccb-decisions · POST /ecos/{eco_ref}/transitions"
    />
  );
}
