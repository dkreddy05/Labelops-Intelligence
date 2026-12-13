import { Link, useParams } from "react-router-dom";
import { AsyncStatePanel } from "@/shared/components/AsyncStatePanel";
import { ImpactRunReportView } from "../components/ImpactRunReportView";
import { useImpactRunQuery } from "../queries/impactEngineQueries";

/**
 * Standalone ImpactRun detail route (/impact-engine/runs/:runId and /impact-runs/:runId).
 */
export function ImpactRunDetailPage() {
  const { runId } = useParams<{ runId: string }>();
  const resolvedRunId = runId ?? "";
  const runQuery = useImpactRunQuery(resolvedRunId);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-5 py-4">
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-900">ImpactRun Detail View</h2>
          <div className="text-xs text-slate-700">
            <span className="font-semibold">Requested Run ID: </span>
            <code className="rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-900">
              {runId ?? "(missing)"}
            </code>
          </div>
        </div>
        <Link
          to="/impact-engine"
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
        >
          Back to Workspace
        </Link>
      </div>

      <AsyncStatePanel
        isLoading={Boolean(resolvedRunId.trim()) && runQuery.isPending}
        error={runQuery.error}
        isEmpty={!resolvedRunId.trim()}
        loadingLabel={`Loading ImpactRun ${resolvedRunId}...`}
        emptyTitle="No Run ID supplied"
        emptyDescription="Provide a valid RUN-* identifier in the route path or execute a run from the workspace."
        onRetry={() => {
          void runQuery.refetch();
        }}
      >
        {runQuery.data && <ImpactRunReportView run={runQuery.data} />}
      </AsyncStatePanel>
    </div>
  );
}
