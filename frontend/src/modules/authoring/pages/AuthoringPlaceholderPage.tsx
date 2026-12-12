import { ModulePlaceholderCard } from "@/shared/components/ModulePlaceholderCard";

export function AuthoringPlaceholderPage() {
  return (
    <ModulePlaceholderCard
      title="Authoring Module"
      scopeBadge="Planned Placeholder"
      description="Route foundation for label content authoring targets and label revision impact summaries. No authoring workflows are implemented in Scope 5.1."
      plannedEndpoint="GET /impact-runs/{run_id}/views/authoring"
    />
  );
}
