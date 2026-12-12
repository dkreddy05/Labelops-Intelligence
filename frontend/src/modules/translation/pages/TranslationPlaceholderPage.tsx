import { ModulePlaceholderCard } from "@/shared/components/ModulePlaceholderCard";

export function TranslationPlaceholderPage() {
  return (
    <ModulePlaceholderCard
      title="Translation Module"
      scopeBadge="Planned Placeholder"
      description="Route foundation for impacted language configurations, LCM-08 notes, and translation UNMAPPED_GAP visibility. No translation workflows are implemented in Scope 5.1."
      plannedEndpoint="GET /impact-runs/{run_id}/views/translation"
    />
  );
}
