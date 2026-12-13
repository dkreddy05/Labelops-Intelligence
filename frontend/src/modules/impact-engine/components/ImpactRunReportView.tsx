import { useMemo, useState } from "react";
import { ClassificationBadge } from "@/shared/components/ClassificationBadge";
import { DisclaimerBanner } from "@/shared/components/DisclaimerBanner";
import { SourceStatusBadge } from "@/shared/components/SourceStatusBadge";
import { VerificationBadge } from "@/shared/components/VerificationBadge";
import type { Classification } from "@/shared/contracts/common";
import type { ImpactFinding, ImpactRun } from "@/shared/contracts/impactRun";
import { cn } from "@/shared/lib/cn";

export interface ImpactRunReportViewProps {
  run: ImpactRun;
}

type ClassificationFilter = "ALL" | Classification;

function formatList(items: readonly string[]): string {
  return items.length > 0 ? items.join(", ") : "—";
}

function FindingRowDetails({ finding }: { finding: ImpactFinding }) {
  return (
    <details className="mt-2 rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">
      <summary className="cursor-pointer font-medium text-slate-900">
        Evidence path ({String(finding.evidence_path.length)}) &amp; trace rows (
        {String(finding.trace_rows.length)})
      </summary>
      <div className="mt-2 space-y-2">
        <div>
          <span className="font-semibold text-slate-800">Evidence path: </span>
          <span className="font-mono">{formatList(finding.evidence_path)}</span>
        </div>

        {finding.artwork_refs.length > 0 && (
          <div>
            <span className="font-semibold text-slate-800">Artwork refs: </span>
            <span className="font-mono">
              {finding.artwork_refs
                .map((art) => `${art.artwork_id} (${art.artwork_revision})`)
                .join(", ")}
            </span>
          </div>
        )}

        {finding.trace_warnings.length > 0 && (
          <div className="rounded border border-amber-300 bg-amber-50 p-1.5 text-amber-950">
            <span className="font-semibold">Trace warnings: </span>
            {finding.trace_warnings.join(" | ")}
          </div>
        )}

        {finding.unconfigured_applicable_markets.length > 0 && (
          <div>
            <span className="font-semibold text-slate-800">
              Unconfigured applicable markets:{" "}
            </span>
            <span className="font-mono">{finding.unconfigured_applicable_markets.join(", ")}</span>
          </div>
        )}

        {finding.non_applicable_config_markets.length > 0 && (
          <div>
            <span className="font-semibold text-slate-800">Non-applicable config markets: </span>
            <span className="font-mono">{finding.non_applicable_config_markets.join(", ")}</span>
          </div>
        )}

        {finding.trace_rows.length > 0 && (
          <div className="overflow-x-auto">
            <table className="min-w-full border-collapse text-left text-[11px]">
              <thead>
                <tr className="border-b border-slate-300 text-slate-600">
                  <th scope="col" className="py-1 pr-3 font-semibold">
                    Row
                  </th>
                  <th scope="col" className="py-1 pr-3 font-semibold">
                    Requirement
                  </th>
                  <th scope="col" className="py-1 pr-3 font-semibold">
                    Market
                  </th>
                  <th scope="col" className="py-1 pr-3 font-semibold">
                    Source Status
                  </th>
                  <th scope="col" className="py-1 pr-3 font-semibold">
                    Effective
                  </th>
                  <th scope="col" className="py-1 font-semibold">
                    Evidence Ref
                  </th>
                </tr>
              </thead>
              <tbody>
                {finding.trace_rows.map((row) => (
                  <tr key={`${row.row}-${row.evidence_ref}`} className="border-b border-slate-200">
                    <td className="py-1 pr-3 font-mono">{row.row}</td>
                    <td className="py-1 pr-3 font-mono">{row.requirement}</td>
                    <td className="py-1 pr-3 font-mono">{row.market}</td>
                    <td className="py-1 pr-3">
                      <SourceStatusBadge sourceStatus={row.source_status} />
                    </td>
                    <td className="py-1 pr-3 font-mono">
                      {row.effective_status} ({row.status_basis})
                    </td>
                    <td className="py-1 font-mono">{row.evidence_ref}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </details>
  );
}

/**
 * Read-only display for an immutable ImpactRun report returned by FastAPI.
 */
export function ImpactRunReportView({ run }: ImpactRunReportViewProps) {
  const [filter, setFilter] = useState<ClassificationFilter>("ALL");

  const counts = useMemo(() => {
    let mustChange = 0;
    let reviewRequired = 0;
    let unmappedGap = 0;
    for (const f of run.findings) {
      if (f.classification === "MUST_CHANGE") mustChange += 1;
      else if (f.classification === "REVIEW_REQUIRED") reviewRequired += 1;
      else unmappedGap += 1;
    }
    return { mustChange, reviewRequired, unmappedGap };
  }, [run.findings]);

  const visibleFindings = useMemo(() => {
    if (filter === "ALL") {
      return run.findings;
    }
    return run.findings.filter((f) => f.classification === filter);
  }, [filter, run.findings]);

  const filterButtons: Array<{ value: ClassificationFilter; label: string; count: number }> = [
    { value: "ALL", label: "All Findings", count: run.findings.length },
    { value: "MUST_CHANGE", label: "MUST_CHANGE", count: counts.mustChange },
    { value: "REVIEW_REQUIRED", label: "REVIEW_REQUIRED", count: counts.reviewRequired },
    { value: "UNMAPPED_GAP", label: "UNMAPPED_GAP", count: counts.unmappedGap },
  ];

  return (
    <div className="space-y-5">
      <DisclaimerBanner disclaimer={run.disclaimer} synthetic={run.synthetic} />

      <section
        aria-label="ImpactRun Metadata"
        className="rounded-lg border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
          <div>
            <h3 className="text-base font-semibold text-slate-900">
              Immutable ImpactRun Report:{" "}
              <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-sm">
                {run.run_id}
              </code>
            </h3>
            <p className="mt-0.5 text-xs text-slate-600">
              Created {run.created_at} · Rules {run.impact_rules_version} / {run.src_rules_version}
            </p>
          </div>
          <span className="rounded border border-slate-300 bg-slate-50 px-2 py-1 font-mono text-xs text-slate-800">
            HWM: {String(run.status_high_water_mark)}
          </span>
        </div>

        <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt className="font-semibold text-slate-500">ECO Reference</dt>
            <dd className="mt-0.5 font-mono text-slate-900">{run.eco_ref}</dd>
          </div>
          <div>
            <dt className="font-semibold text-slate-500">Manifest ID</dt>
            <dd className="mt-0.5 font-mono text-slate-900">{run.manifest_id}</dd>
          </div>
          <div>
            <dt className="font-semibold text-slate-500">Build ID</dt>
            <dd className="mt-0.5 font-mono text-slate-900">{run.build_id}</dd>
          </div>
          <div>
            <dt className="font-semibold text-slate-500">Graph Checksum</dt>
            <dd className="mt-0.5 truncate font-mono text-slate-900" title={run.graph_checksum}>
              {run.graph_checksum}
            </dd>
          </div>
        </dl>

        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          <div className="rounded border border-rose-200 bg-rose-50 px-3 py-2">
            <div className="text-[11px] font-semibold uppercase text-rose-900">Must Change</div>
            <div className="font-mono text-lg font-bold text-rose-950">
              {String(counts.mustChange)}
            </div>
          </div>
          <div className="rounded border border-amber-200 bg-amber-50 px-3 py-2">
            <div className="text-[11px] font-semibold uppercase text-amber-950">Review Required</div>
            <div className="font-mono text-lg font-bold text-amber-950">
              {String(counts.reviewRequired)}
            </div>
          </div>
          <div className="rounded border border-violet-200 bg-violet-50 px-3 py-2">
            <div className="text-[11px] font-semibold uppercase text-violet-950">Unmapped Gaps</div>
            <div className="font-mono text-lg font-bold text-violet-950">
              {String(counts.unmappedGap)}
            </div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
            <div className="text-[11px] font-semibold uppercase text-slate-700">Excluded Links</div>
            <div className="font-mono text-lg font-bold text-slate-900">
              {String(run.excluded_links.length)}
            </div>
          </div>
        </div>
      </section>

      <section
        aria-label="Impact Findings"
        className="rounded-lg border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h4 className="text-sm font-semibold text-slate-900">
            Findings ({String(visibleFindings.length)})
          </h4>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter findings">
            {filterButtons.map((btn) => (
              <button
                key={btn.value}
                type="button"
                onClick={() => {
                  setFilter(btn.value);
                }}
                aria-pressed={filter === btn.value}
                className={cn(
                  "rounded border px-2.5 py-1 text-xs font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700",
                  filter === btn.value
                    ? "border-sky-800 bg-sky-800 text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100",
                )}
              >
                {btn.label} ({String(btn.count)})
              </button>
            ))}
          </div>
        </div>

        {visibleFindings.length === 0 ? (
          <p className="mt-3 text-xs text-slate-600">No findings match the active filter.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-300 text-slate-600">
                  <th scope="col" className="py-2 pr-3 font-semibold">
                    Finding / Subject
                  </th>
                  <th scope="col" className="py-2 pr-3 font-semibold">
                    Classification
                  </th>
                  <th scope="col" className="py-2 pr-3 font-semibold">
                    Status &amp; Basis
                  </th>
                  <th scope="col" className="py-2 pr-3 font-semibold">
                    Proposed Content / Derivation
                  </th>
                  <th scope="col" className="py-2 pr-3 font-semibold">
                    Targets (Labels / Markets / Langs)
                  </th>
                  <th scope="col" className="py-2 font-semibold">
                    Evidence
                  </th>
                </tr>
              </thead>
              <tbody>
                {visibleFindings.map((finding) => (
                  <tr key={finding.finding_id} className="border-b border-slate-200 align-top">
                    <td className="py-2.5 pr-3">
                      <div className="font-mono font-semibold text-slate-900">
                        {finding.finding_id}
                      </div>
                      <div className="font-mono text-[11px] text-slate-700">
                        {finding.subject_key}
                      </div>
                      <div className="text-slate-700">{finding.subject_label}</div>
                    </td>
                    <td className="py-2.5 pr-3">
                      <ClassificationBadge classification={finding.classification} />
                    </td>
                    <td className="py-2.5 pr-3">
                      {finding.effective_status ? (
                        <VerificationBadge
                          effectiveStatus={finding.effective_status}
                          statusBasis={finding.status_basis}
                        />
                      ) : (
                        <span className="font-mono text-slate-500">—</span>
                      )}
                    </td>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-slate-900">
                        {finding.proposed_content ?? "—"}
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] text-slate-600">
                        {finding.derivation_type ?? "UNMAPPED"}
                      </div>
                    </td>
                    <td className="py-2.5 pr-3 text-[11px]">
                      <div>
                        <span className="font-semibold text-slate-700">Labels: </span>
                        <span className="font-mono">{formatList(finding.label_revisions)}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-slate-700">Markets: </span>
                        <span className="font-mono">{formatList(finding.markets)}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-slate-700">Languages: </span>
                        <span className="font-mono">{formatList(finding.languages)}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-slate-700">Packaging: </span>
                        <span className="font-mono">{formatList(finding.packaging)}</span>
                      </div>
                    </td>
                    <td className="py-2.5">
                      <div className="font-mono text-[11px] text-slate-900">
                        {finding.evidence_ref}
                      </div>
                      <FindingRowDetails finding={finding} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section
          aria-label="Excluded Links"
          className="rounded-lg border border-slate-200 bg-white p-4"
        >
          <h4 className="text-sm font-semibold text-slate-900">
            Excluded Links ({String(run.excluded_links.length)})
          </h4>
          {run.excluded_links.length === 0 ? (
            <p className="mt-2 text-xs text-slate-600">No excluded links in this run.</p>
          ) : (
            <div className="mt-2 overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-300 text-slate-600">
                    <th scope="col" className="py-1.5 pr-3 font-semibold">
                      Element / Link
                    </th>
                    <th scope="col" className="py-1.5 pr-3 font-semibold">
                      Verification &amp; Origin
                    </th>
                    <th scope="col" className="py-1.5 font-semibold">
                      Rationale / Evidence
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {run.excluded_links.map((link) => (
                    <tr key={link.link_key} className="border-b border-slate-200 align-top">
                      <td className="py-2 pr-3 font-mono">
                        <div className="font-semibold text-slate-900">{link.element}</div>
                        <div className="text-[11px] text-slate-600">{link.link_key}</div>
                      </td>
                      <td className="py-2 pr-3">
                        <VerificationBadge
                          effectiveStatus={link.effective_status}
                          origin={link.origin}
                          statusBasis={link.status_basis}
                        />
                        <div className="mt-1 font-mono text-[11px] text-slate-600">
                          release: {link.status_at_release}
                        </div>
                      </td>
                      <td className="py-2 text-xs text-slate-800">
                        <div>{link.rationale ?? "—"}</div>
                        <div className="mt-0.5 font-mono text-[11px] text-slate-600">
                          {link.evidence_ref}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section
          aria-label="Declared vs Computed Reconciliation"
          className="rounded-lg border border-slate-200 bg-white p-4"
        >
          <h4 className="text-sm font-semibold text-slate-900">
            Declared vs Computed Reconciliation
          </h4>
          <dl className="mt-2 space-y-2 text-xs">
            <div>
              <dt className="font-semibold text-slate-700">
                Declared Elements ({String(run.declared_vs_computed.declared_elements.length)})
              </dt>
              <dd className="font-mono text-slate-900">
                {formatList(run.declared_vs_computed.declared_elements)}
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-slate-700">
                Computed Elements ({String(run.declared_vs_computed.computed_elements.length)})
              </dt>
              <dd className="font-mono text-slate-900">
                {formatList(run.declared_vs_computed.computed_elements)}
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-emerald-900">
                Matched ({String(run.declared_vs_computed.matched.length)})
              </dt>
              <dd className="font-mono text-emerald-950">
                {formatList(run.declared_vs_computed.matched)}
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-amber-900">
                Declared Only ({String(run.declared_vs_computed.declared_only.length)})
              </dt>
              <dd className="font-mono text-amber-950">
                {formatList(run.declared_vs_computed.declared_only)}
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-rose-900">
                Computed Additional (Undeclared) (
                {String(run.declared_vs_computed.computed_additional.length)})
              </dt>
              <dd className="font-mono text-rose-950">
                {formatList(run.declared_vs_computed.computed_additional)}
              </dd>
            </div>
          </dl>
        </section>
      </div>

      <section
        aria-label="Validation Summary and Scope Keys"
        className="rounded-lg border border-slate-200 bg-white p-4 text-xs"
      >
        <h4 className="text-sm font-semibold text-slate-900">
          Validation Summary &amp; Scope Keys
        </h4>
        <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <span className="font-semibold text-slate-700">Freeze gaps: </span>
            <span className="font-mono">{formatList(run.validation_summary.freeze_gaps)}</span>
          </div>
          <div>
            <span className="font-semibold text-slate-700">Runtime gaps: </span>
            <span className="font-mono">{formatList(run.validation_summary.runtime_gaps)}</span>
          </div>
          <div>
            <span className="font-semibold text-slate-700">In-scope gaps: </span>
            <span className="font-mono">{formatList(run.validation_summary.in_scope_gaps)}</span>
          </div>
          <div>
            <span className="font-semibold text-slate-700">Out-of-scope gaps: </span>
            <span className="font-mono">
              {formatList(run.validation_summary.out_of_scope_gaps)}
            </span>
          </div>
          <div>
            <span className="font-semibold text-slate-700">Info notes: </span>
            <span>{formatList(run.validation_summary.info_notes)}</span>
          </div>
          <div>
            <span className="font-semibold text-slate-700">Scope keys: </span>
            <span className="font-mono">{formatList(run.scope_keys)}</span>
          </div>
        </div>
      </section>
    </div>
  );
}
