import { ModulePlaceholderCard } from "@/shared/components/ModulePlaceholderCard";

export function ArtworkPlaceholderPage() {
  return (
    <ModulePlaceholderCard
      title="Artwork Verification Module"
      scopeBadge="Planned Placeholder"
      description="Route foundation for impacted artwork revisions, packaging targets, and future verification workflows. No artwork workflows are implemented in Scope 5.1."
      plannedEndpoint="GET /impact-runs/{run_id}/views/artwork"
    />
  );
}
