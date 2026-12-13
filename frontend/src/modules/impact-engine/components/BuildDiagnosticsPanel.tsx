import { AsyncStatePanel } from "@/shared/components/AsyncStatePanel";
import { VerificationBadge } from "@/shared/components/VerificationBadge";
import { useBuildCandidatesQuery, useBuildGapsQuery } from "../queries/impactEngineQueries";

export interface BuildDiagnosticsPanelProps {
  buildId: string;
  ecoKey: string;
}

/**
 * P1 diagnostic explorer rendering Neo4j graph gaps and raw candidates for a COMPLETE build.
 */
export function BuildDiagnosticsPanel({ buildId, ecoKey }: BuildDiagnosticsPanelProps) {
  const gapsQuery = useBuildGapsQuery(buildId);
  const candidatesQuery = useBuildCandidatesQuery(buildId, ecoKey);

  return (
    <div className="space-y-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-semibold text-slate-900">
          Graph Diagnostics: Candidates &amp; Gaps
        </h4>
        <span className="font-mono text-xs text-slate-600">
          build={buildId} · eco_key={ecoKey}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded border border-slate-200 bg-white p-3">
          <h5 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-700">
            Graph Gaps ({String(gapsQuery.data?.gaps.length ?? 0)})
          </h5>
          <AsyncStatePanel
            isLoading={gapsQuery.isPending}
            error={gapsQuery.error}
            isEmpty={gapsQuery.data !== undefined && gapsQuery.data.gaps.length === 0}
            loadingLabel="Loading graph gaps..."
            emptyTitle="No graph gaps reported"
            emptyDescription="No structural V-10 through V-14 gaps detected in this build."
            onRetry={() => {
              void gapsQuery.refetch();
            }}
          >
            <div className="overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-300 text-slate-600">
                    <th scope="col" className="py-1.5 pr-2 font-semibold">
                      Rule
                    </th>
                    <th scope="col" className="py-1.5 pr-2 font-semibold">
                      Subject
                    </th>
                    <th scope="col" className="py-1.5 font-semibold">
                      Subject Keys
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {gapsQuery.data?.gaps.map((gap) => (
                    <tr key={gap.gap_id} className="border-b border-slate-200">
                      <td className="py-1.5 pr-2 font-mono font-semibold">{gap.rule}</td>
                      <td className="py-1.5 pr-2 font-mono">{gap.subject}</td>
                      <td className="py-1.5 font-mono">{gap.subject_keys.join(", ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </AsyncStatePanel>
        </div>

        <div className="rounded border border-slate-200 bg-white p-3">
          <h5 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-700">
            Raw Graph Candidates ({String(candidatesQuery.data?.candidates.length ?? 0)})
          </h5>
          <AsyncStatePanel
            isLoading={candidatesQuery.isPending}
            error={candidatesQuery.error}
            isEmpty={
              candidatesQuery.data !== undefined && candidatesQuery.data.candidates.length === 0
            }
            loadingLabel="Loading graph candidates..."
            emptyTitle="No graph candidates found"
            emptyDescription="No active candidate elements matched this ECO key."
            onRetry={() => {
              void candidatesQuery.refetch();
            }}
          >
            <div className="overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-300 text-slate-600">
                    <th scope="col" className="py-1.5 pr-2 font-semibold">
                      Element
                    </th>
                    <th scope="col" className="py-1.5 pr-2 font-semibold">
                      Origin &amp; Release Status
                    </th>
                    <th scope="col" className="py-1.5 font-semibold">
                      Proposed
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {candidatesQuery.data?.candidates.map((cand) => (
                    <tr key={cand.link_key} className="border-b border-slate-200 align-top">
                      <td className="py-1.5 pr-2">
                        <div className="font-mono font-semibold text-slate-900">
                          {cand.element}
                        </div>
                        <div className="text-[11px] text-slate-700">{cand.name}</div>
                      </td>
                      <td className="py-1.5 pr-2">
                        <VerificationBadge
                          effectiveStatus={cand.status_at_release}
                          origin={cand.origin}
                        />
                      </td>
                      <td className="py-1.5 text-slate-800">{cand.proposed_content ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </AsyncStatePanel>
        </div>
      </div>
    </div>
  );
}
