import { useParams } from "react-router-dom";
import { ModulePlaceholderCard } from "@/shared/components/ModulePlaceholderCard";

/**
 * Scope 5.1/5.2 Step 1 route placeholder for /impact-engine/runs/:runId and /impact-runs/:runId.
 */
export function ImpactRunDetailPlaceholderPage() {
  const { runId } = useParams<{ runId: string }>();

  return (
    <div className="space-y-4">
      <ModulePlaceholderCard
        title="ImpactRun Detail View"
        scopeBadge="Step 1 Route Placeholder"
        description="Immutable ImpactRun report inspection will be implemented here in later Scope 5.2 steps."
        plannedEndpoint="GET /impact-runs/{run_id}"
      />

      <div className="rounded-md border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800">
        <span className="font-semibold">Requested Run ID: </span>
        <code className="rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-900">
          {runId ?? "(missing)"}
        </code>
      </div>
    </div>
  );
}
