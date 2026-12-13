import { useState, type SyntheticEvent } from "react";
import { Link } from "react-router-dom";
import { AsyncStatePanel } from "@/shared/components/AsyncStatePanel";
import { SourceStatusBadge } from "@/shared/components/SourceStatusBadge";
import { useActorAttribution } from "@/shared/context/actorAttribution";
import type { EcoState } from "@/shared/contracts/common";
import type { EcoTransitionResponse } from "@/shared/contracts/governance";
import { cn } from "@/shared/lib/cn";
import { BuildDiagnosticsPanel } from "../components/BuildDiagnosticsPanel";
import { ImpactRunReportView } from "../components/ImpactRunReportView";
import { useStartImpactRunMutation } from "../hooks/useStartImpactRunMutation";
import {
  useBuildGraphMutation,
  useFreezeManifestMutation,
  useImpactRunQuery,
  useTransitionEcoMutation,
  useValidateSourceDocsMutation,
} from "../queries/impactEngineQueries";
import { useImpactSessionHistory } from "../state/impactSessionHistory";

export function ImpactEngineWorkspacePage() {
  const { attribution } = useActorAttribution();
  const { entries: sessionRuns, clearHistory } = useImpactSessionHistory();

  const validateMutation = useValidateSourceDocsMutation();
  const freezeMutation = useFreezeManifestMutation();
  const buildMutation = useBuildGraphMutation();
  const transitionMutation = useTransitionEcoMutation();
  const startRunMutation = useStartImpactRunMutation();

  const [manifestId, setManifestId] = useState("");
  const [buildId, setBuildId] = useState("");
  const [ecoRef, setEcoRef] = useState("ECO-1042@A");
  const [ecoContentHash, setEcoContentHash] = useState("");
  const [transitionRationale, setTransitionRationale] = useState(
    "Prototype impact assessment workflow",
  );
  const [lastTransition, setLastTransition] = useState<EcoTransitionResponse | null>(null);
  const [showDiagnostics, setShowDiagnostics] = useState(false);

  const [lookupInput, setLookupInput] = useState("");
  const [activeRunId, setActiveRunId] = useState("");
  const activeRunQuery = useImpactRunQuery(activeRunId);

  const handleValidateDocs = () => {
    validateMutation.mutate();
  };

  const handleFreezeManifest = () => {
    if (!attribution) {
      return;
    }
    freezeMutation.mutate(
      {
        frozen_by: attribution.actorId,
        frozen_by_role: attribution.actorRole,
      },
      {
        onSuccess: (manifest) => {
          setManifestId(manifest.manifest_id);
          const ecoEntry = manifest.entries.find((e) => e.doc_type === "ECO");
          if (ecoEntry) {
            setEcoRef(ecoEntry.doc_ref);
            setEcoContentHash(ecoEntry.sha256);
          }
        },
      },
    );
  };

  const handleBuildGraph = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedManifestId = manifestId.trim();
    if (!trimmedManifestId) {
      return;
    }
    buildMutation.mutate(
      { manifest_id: trimmedManifestId },
      {
        onSuccess: (res) => {
          setBuildId(res.build_id);
        },
      },
    );
  };

  const handleTransitionEco = (toState: Extract<EcoState, "PROPOSED" | "UNDER_IMPACT_ASSESSMENT">) => {
    if (!attribution) {
      return;
    }
    const trimmedEco = ecoRef.trim();
    const trimmedManifest = manifestId.trim();
    if (!trimmedEco) {
      return;
    }
    transitionMutation.mutate(
      {
        ecoRef: trimmedEco,
        payload: {
          to_state: toState,
          actor_id: attribution.actorId,
          actor_role: attribution.actorRole,
          rationale: transitionRationale.trim() || "Prototype workflow transition",
          ...(trimmedManifest ? { manifest_id: trimmedManifest } : {}),
        },
      },
      {
        onSuccess: (res) => {
          setLastTransition(res);
        },
      },
    );
  };

  const handleStartImpactRun = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    startRunMutation.mutate(
      {
        eco_ref: ecoRef.trim(),
        eco_content_hash: ecoContentHash.trim(),
        manifest_id: manifestId.trim(),
      },
      {
        onSuccess: (run) => {
          setActiveRunId(run.run_id);
          setLookupInput(run.run_id);
        },
      },
    );
  };

  const handleLookupSubmit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = lookupInput.trim();
    if (trimmed) {
      setActiveRunId(trimmed);
    }
  };

  const validationFindings =
    validateMutation.data?.findings ?? validateMutation.data?.parse_findings ?? [];
  const displayedRun =
    startRunMutation.data && startRunMutation.data.run_id === activeRunId
      ? startRunMutation.data
      : activeRunQuery.data;
  const activeEcoKey = ecoRef.trim().split("@")[0] ?? "";

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Impact Engine Workspace</h2>
            <p className="mt-0.5 text-xs text-slate-600">
              End-to-end deterministic prototype: Validate Source Docs → Freeze Manifest → Build
              Graph → Transition ECO → Execute Impact Run → Inspect Report.
            </p>
          </div>
          <span className="rounded border border-sky-300 bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-900">
            Live FastAPI Pipeline
          </span>
        </div>
      </section>

      {/* Step 1: Validate Source Documents */}
      <section
        aria-label="Step 1: Validate Source Documents"
        className="rounded-lg border border-slate-200 bg-white p-5 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              1. Validate Source Documents
            </h3>
            <p className="text-xs text-slate-600">
              Runs backend validation rules on <code className="font-mono">data_root/source-docs</code>.
            </p>
          </div>
          <button
            type="button"
            onClick={handleValidateDocs}
            disabled={validateMutation.isPending}
            className="rounded-md border border-sky-800 bg-sky-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-900 disabled:opacity-50"
          >
            {validateMutation.isPending ? "Validating..." : "Validate Source Documents"}
          </button>
        </div>

        {(validateMutation.isPending || validateMutation.error) && (
          <AsyncStatePanel
            isLoading={validateMutation.isPending}
            error={validateMutation.error}
            loadingLabel="Validating YAML source documents..."
            onRetry={handleValidateDocs}
          />
        )}

        {validateMutation.data && (
          <div className="space-y-3 rounded border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <span
                className={cn(
                  "rounded border px-2 py-0.5 font-mono font-semibold",
                  validateMutation.data.valid
                    ? "border-emerald-700 bg-emerald-50 text-emerald-950"
                    : "border-rose-700 bg-rose-50 text-rose-900",
                )}
              >
                {validateMutation.data.valid ? "VALID" : "INVALID"}
              </span>
              {validateMutation.data.ruleset_version && (
                <span className="font-mono text-slate-700">
                  Rules: {validateMutation.data.ruleset_version}
                </span>
              )}
              {validateMutation.data.errors !== undefined && (
                <span className="font-mono text-slate-700">
                  Errors: {String(validateMutation.data.errors)} · Gaps:{" "}
                  {String(validateMutation.data.gaps ?? 0)} · Infos:{" "}
                  {String(validateMutation.data.infos ?? 0)}
                </span>
              )}
            </div>

            {validationFindings.length > 0 && (
              <div className="overflow-x-auto rounded border border-slate-200 bg-white p-2">
                <table className="min-w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-300 text-slate-600">
                      <th scope="col" className="py-1 pr-3 font-semibold">
                        Rule
                      </th>
                      <th scope="col" className="py-1 pr-3 font-semibold">
                        Severity
                      </th>
                      <th scope="col" className="py-1 pr-3 font-semibold">
                        Subject
                      </th>
                      <th scope="col" className="py-1 font-semibold">
                        Message
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {validationFindings.map((f, idx) => (
                      <tr key={`${f.rule}-${f.subject}-${String(idx)}`} className="border-b border-slate-200">
                        <td className="py-1 pr-3 font-mono font-semibold">{f.rule}</td>
                        <td className="py-1 pr-3 font-mono">{f.severity}</td>
                        <td className="py-1 pr-3 font-mono">{f.subject}</td>
                        <td className="py-1 text-slate-800">{f.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Step 2: Freeze Manifest */}
      <section
        aria-label="Step 2: Freeze Manifest"
        className="rounded-lg border border-slate-200 bg-white p-5 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">2. Freeze Manifest</h3>
            <p className="text-xs text-slate-600">
              Requires an authorized human actor in <code className="font-mono">REF-LABELOPS</code>{" "}
              (e.g. <code className="font-mono">USR-SYN-03</code> /{" "}
              <code className="font-mono">LABELING_LEAD</code>).
            </p>
          </div>
          <button
            type="button"
            onClick={handleFreezeManifest}
            disabled={attribution === null || freezeMutation.isPending}
            className="rounded-md border border-sky-800 bg-sky-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-900 disabled:opacity-50"
          >
            {freezeMutation.isPending ? "Freezing..." : "Freeze Manifest"}
          </button>
        </div>

        {attribution === null && (
          <div
            role="status"
            className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950"
          >
            Select an unauthenticated prototype actor via the header{" "}
            <span className="font-semibold">Change</span> attribution button (for example{" "}
            <code className="font-mono">USR-SYN-03</code> /{" "}
            <code className="font-mono">LABELING_LEAD</code>) before freezing a manifest.
          </div>
        )}

        {(freezeMutation.isPending || freezeMutation.error) && (
          <AsyncStatePanel
            isLoading={freezeMutation.isPending}
            error={freezeMutation.error}
            loadingLabel="Freezing source document manifest..."
            onRetry={handleFreezeManifest}
          />
        )}

        {freezeMutation.data && (
          <div className="space-y-2 rounded border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-semibold text-slate-900">
                Manifest ID:{" "}
                <code className="rounded bg-white px-1.5 py-0.5 font-mono">
                  {freezeMutation.data.manifest_id}
                </code>
              </span>
              <span className="font-mono text-slate-700">
                By: {freezeMutation.data.frozen_by}
              </span>
              <span className="font-mono text-slate-700">
                Entries: {String(freezeMutation.data.entries.length)}
              </span>
            </div>
            <div className="overflow-x-auto rounded border border-slate-200 bg-white p-2">
              <table className="min-w-full border-collapse text-left text-[11px]">
                <thead>
                  <tr className="border-b border-slate-300 text-slate-600">
                    <th scope="col" className="py-1 pr-3 font-semibold">
                      Doc Ref
                    </th>
                    <th scope="col" className="py-1 pr-3 font-semibold">
                      Type
                    </th>
                    <th scope="col" className="py-1 pr-3 font-semibold">
                      Status at Freeze
                    </th>
                    <th scope="col" className="py-1 font-semibold">
                      SHA-256
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {freezeMutation.data.entries.map((entry) => (
                    <tr key={entry.doc_ref} className="border-b border-slate-200">
                      <td className="py-1 pr-3 font-mono font-semibold">{entry.doc_ref}</td>
                      <td className="py-1 pr-3 font-mono">{entry.doc_type}</td>
                      <td className="py-1 pr-3">
                        <SourceStatusBadge sourceStatus={entry.status_at_freeze} />
                      </td>
                      <td className="py-1 font-mono text-slate-700">{entry.sha256}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {/* Step 3: Build Knowledge Graph */}
      <section
        aria-label="Step 3: Build Knowledge Graph"
        className="rounded-lg border border-slate-200 bg-white p-5 space-y-3"
      >
        <h3 className="text-sm font-semibold text-slate-900">3. Build Knowledge Graph (Neo4j)</h3>
        <form onSubmit={handleBuildGraph} className="flex flex-wrap items-end gap-3">
          <div className="min-w-64 flex-1">
            <label htmlFor="build-manifest-id" className="mb-1 block text-xs font-semibold text-slate-800">
              Manifest ID
            </label>
            <input
              id="build-manifest-id"
              type="text"
              value={manifestId}
              onChange={(e) => {
                setManifestId(e.target.value);
              }}
              placeholder="MAN-ce8cb2aedaa7c8fa"
              className="w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs text-slate-900"
            />
          </div>
          <button
            type="submit"
            disabled={!manifestId.trim() || buildMutation.isPending}
            className="rounded-md border border-sky-800 bg-sky-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-900 disabled:opacity-50"
          >
            {buildMutation.isPending ? "Building Graph..." : "Build Graph"}
          </button>
          {buildId.trim() && (
            <button
              type="button"
              onClick={() => {
                setShowDiagnostics((prev) => !prev);
              }}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100"
            >
              {showDiagnostics ? "Hide Diagnostics" : "Inspect Candidates & Gaps"}
            </button>
          )}
        </form>

        {(buildMutation.isPending || buildMutation.error) && (
          <AsyncStatePanel
            isLoading={buildMutation.isPending}
            error={buildMutation.error}
            loadingLabel="Loading graph into Neo4j..."
          />
        )}

        {buildMutation.data && (
          <div className="flex flex-wrap items-center gap-3 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
            <span className="rounded border border-emerald-700 bg-emerald-50 px-2 py-0.5 font-mono font-semibold text-emerald-950">
              {buildMutation.data.outcome}
            </span>
            <span>
              Build ID: <code className="font-mono font-semibold">{buildMutation.data.build_id}</code>
            </span>
            <span className="font-mono text-slate-700">
              Nodes: {String(buildMutation.data.node_count ?? 0)} · Rels:{" "}
              {String(buildMutation.data.rel_count ?? 0)}
            </span>
            {buildMutation.data.checksum && (
              <span className="font-mono text-slate-600">{buildMutation.data.checksum}</span>
            )}
          </div>
        )}

        {showDiagnostics && buildId.trim() && activeEcoKey && (
          <BuildDiagnosticsPanel buildId={buildId.trim()} ecoKey={activeEcoKey} />
        )}
      </section>

      {/* Step 3b: Governance Gate — ECO Lifecycle Transition */}
      <section
        aria-label="ECO Lifecycle Precondition Gate"
        className="rounded-lg border border-slate-200 bg-white p-5 space-y-3"
      >
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Governance Gate: Transition ECO to <code className="font-mono">UNDER_IMPACT_ASSESSMENT</code>
          </h3>
          <p className="mt-0.5 text-xs text-slate-600">
            Backend precondition W-01 requires an ECO to advance from unset →{" "}
            <code className="font-mono">PROPOSED</code> →{" "}
            <code className="font-mono">UNDER_IMPACT_ASSESSMENT</code> before{" "}
            <code className="font-mono">POST /impact-runs</code> executes.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="eco-gate-ref" className="mb-1 block text-xs font-semibold text-slate-800">
              ECO Reference
            </label>
            <input
              id="eco-gate-ref"
              type="text"
              value={ecoRef}
              onChange={(e) => {
                setEcoRef(e.target.value);
              }}
              className="w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="eco-gate-rationale" className="mb-1 block text-xs font-semibold text-slate-800">
              Transition Rationale
            </label>
            <input
              id="eco-gate-rationale"
              type="text"
              value={transitionRationale}
              onChange={(e) => {
                setTransitionRationale(e.target.value);
              }}
              className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={attribution === null || !ecoRef.trim() || transitionMutation.isPending}
            onClick={() => {
              handleTransitionEco("PROPOSED");
            }}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:opacity-50"
          >
            1. Transition to PROPOSED
          </button>
          <button
            type="button"
            disabled={attribution === null || !ecoRef.trim() || transitionMutation.isPending}
            onClick={() => {
              handleTransitionEco("UNDER_IMPACT_ASSESSMENT");
            }}
            className="rounded-md border border-sky-800 bg-sky-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-900 disabled:opacity-50"
          >
            2. Transition to UNDER_IMPACT_ASSESSMENT
          </button>
        </div>

        {(transitionMutation.isPending || transitionMutation.error) && (
          <AsyncStatePanel
            isLoading={transitionMutation.isPending}
            error={transitionMutation.error}
            loadingLabel="Recording governed ECO lifecycle transition..."
          />
        )}

        {lastTransition && (
          <div className="rounded border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-950">
            Transition #{String(lastTransition.transition_id)} recorded:{" "}
            <code className="font-mono font-semibold">{lastTransition.eco_ref}</code> →{" "}
            <code className="font-mono font-semibold">{lastTransition.to_state}</code>
          </div>
        )}
      </section>

      {/* Step 4: Execute Impact Run */}
      <section
        aria-label="Step 4: Execute Impact Run"
        className="rounded-lg border border-slate-200 bg-white p-5 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">4. Execute Impact Run</h3>
          {startRunMutation.activeIdempotencyKey && (
            <span className="font-mono text-[11px] text-slate-600">
              Idempotency-Key: {startRunMutation.activeIdempotencyKey}
            </span>
          )}
        </div>

        <form onSubmit={handleStartImpactRun} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label htmlFor="run-eco-ref" className="mb-1 block text-xs font-semibold text-slate-800">
                ECO Reference
              </label>
              <input
                id="run-eco-ref"
                type="text"
                value={ecoRef}
                onChange={(e) => {
                  setEcoRef(e.target.value);
                }}
                placeholder="ECO-1042@A"
                className="w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="run-manifest-id" className="mb-1 block text-xs font-semibold text-slate-800">
                Manifest ID
              </label>
              <input
                id="run-manifest-id"
                type="text"
                value={manifestId}
                onChange={(e) => {
                  setManifestId(e.target.value);
                }}
                placeholder="MAN-ce8cb2aedaa7c8fa"
                className="w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="run-eco-hash" className="mb-1 block text-xs font-semibold text-slate-800">
                ECO Content Hash (SHA-256)
              </label>
              <input
                id="run-eco-hash"
                type="text"
                value={ecoContentHash}
                onChange={(e) => {
                  setEcoContentHash(e.target.value);
                }}
                placeholder="64-character SHA-256 hex"
                className="w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs text-slate-900"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              disabled={
                !ecoRef.trim() ||
                !manifestId.trim() ||
                !ecoContentHash.trim() ||
                startRunMutation.isPending
              }
              className="rounded-md border border-sky-800 bg-sky-800 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-sky-900 disabled:opacity-50"
            >
              {startRunMutation.isPending ? "Executing Impact Run..." : "Execute Impact Run"}
            </button>
            {startRunMutation.activeIdempotencyKey && !startRunMutation.isPending && (
              <button
                type="button"
                onClick={startRunMutation.resetIdempotencyKey}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                Reset Idempotency Key
              </button>
            )}
          </div>
        </form>

        {(startRunMutation.isPending || startRunMutation.error) && (
          <AsyncStatePanel
            isLoading={startRunMutation.isPending}
            error={startRunMutation.error}
            loadingLabel="Running impact classification against Neo4j and PostgreSQL..."
          />
        )}
      </section>

      {/* Step 5: Report Inspector & In-Memory Session History */}
      <section
        aria-label="Step 5: ImpactRun Inspector and Session History"
        className="space-y-4 rounded-lg border border-slate-200 bg-white p-5"
      >
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              5. Inspect ImpactRun Report
            </h3>
            <p className="text-xs text-slate-600">
              Inspect the latest run or fetch any persisted run ID from PostgreSQL.
            </p>
          </div>
          <form onSubmit={handleLookupSubmit} className="flex items-end gap-2">
            <div>
              <label htmlFor="lookup-run-id" className="mb-1 block text-xs font-semibold text-slate-800">
                Run ID
              </label>
              <input
                id="lookup-run-id"
                type="text"
                value={lookupInput}
                onChange={(e) => {
                  setLookupInput(e.target.value);
                }}
                placeholder="RUN-..."
                className="rounded border border-slate-300 px-2.5 py-1.5 font-mono text-xs text-slate-900"
              />
            </div>
            <button
              type="submit"
              disabled={!lookupInput.trim()}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:opacity-50"
            >
              Load Run
            </button>
          </form>
        </div>

        {sessionRuns.length > 0 && (
          <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="mb-2 flex items-center justify-between">
              <span className="font-semibold text-slate-800">
                In-Memory Session History ({String(sessionRuns.length)})
              </span>
              <button
                type="button"
                onClick={clearHistory}
                className="text-xs font-medium text-slate-600 underline hover:text-slate-900"
              >
                Clear Session History
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              {sessionRuns.map((entry) => (
                <div
                  key={entry.runId}
                  className={cn(
                    "inline-flex items-center gap-2 rounded border px-2.5 py-1",
                    activeRunId === entry.runId
                      ? "border-sky-700 bg-sky-50 text-sky-950"
                      : "border-slate-300 bg-white text-slate-800",
                  )}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setActiveRunId(entry.runId);
                      setLookupInput(entry.runId);
                    }}
                    className="font-mono font-semibold hover:underline"
                  >
                    {entry.runId}
                  </button>
                  <span className="text-[11px] text-slate-600">
                    {entry.ecoRef} · {String(entry.findingCount)} findings
                  </span>
                  <Link
                    to={`/impact-engine/runs/${encodeURIComponent(entry.runId)}`}
                    className="text-[11px] font-semibold text-sky-800 underline"
                  >
                    Open Route
                  </Link>
                </div>
              ))}
            </div>
          </div>
        )}

        <AsyncStatePanel
          isLoading={Boolean(activeRunId) && activeRunQuery.isPending && !displayedRun}
          error={!displayedRun ? activeRunQuery.error : null}
          isEmpty={!activeRunId && !displayedRun}
          loadingLabel="Loading ImpactRun report..."
          emptyTitle="No Impact Run loaded yet"
          emptyDescription="Complete Steps 1–4 above or enter an existing RUN-* ID to inspect findings, excluded links, and reconciliation."
        >
          {displayedRun && <ImpactRunReportView run={displayedRun} />}
        </AsyncStatePanel>
      </section>
    </div>
  );
}
