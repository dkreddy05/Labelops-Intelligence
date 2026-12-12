import { AlertTriangle, CheckCircle2, Loader2, PowerOff, RefreshCw, WifiOff } from "lucide-react";
import { useReadinessQuery } from "@/shared/api/health";
import { cn } from "@/shared/lib/cn";

export function ReadinessIndicator() {
  const { data, isPending, isFetching, refetch } = useReadinessQuery();

  const statusView = (() => {
    if (isPending || !data) {
      return {
        label: "Checking API readiness...",
        sublabel: null as string | null,
        classes: "border-slate-400 bg-slate-100 text-slate-800",
        Icon: Loader2,
        spin: true,
      };
    }
    if (data.status === "ready") {
      return {
        label: "API Ready",
        sublabel: data.checks
          ? `PG: ${data.checks.postgres} · Neo4j: ${data.checks.neo4j}`
          : null,
        classes: "border-emerald-700 bg-emerald-50 text-emerald-950",
        Icon: CheckCircle2,
        spin: false,
      };
    }
    if (data.status === "shutting_down") {
      return {
        label: "Backend Shutting Down",
        sublabel: data.shutdownTimedOut ? "drain grace expired (503)" : "draining requests (503)",
        classes: "border-rose-700 bg-rose-50 text-rose-950",
        Icon: PowerOff,
        spin: false,
      };
    }
    if (data.status === "unavailable") {
      return {
        label: "Dependencies Unavailable",
        sublabel: data.checks
          ? `PG: ${data.checks.postgres} · Neo4j: ${data.checks.neo4j}`
          : "backend reported 503 unavailable",
        classes: "border-amber-700 bg-amber-50 text-amber-950",
        Icon: AlertTriangle,
        spin: false,
      };
    }
    return {
      label: "API Unreachable",
      sublabel: "Start FastAPI on :8000",
      classes: "border-rose-700 bg-rose-50 text-rose-950",
      Icon: WifiOff,
      spin: false,
    };
  })();

  const StatusIcon = statusView.Icon;

  return (
    <div className="flex items-center gap-2">
      <div
        role="status"
        aria-live="polite"
        className={cn(
          "inline-flex items-center gap-2 rounded-md border px-2.5 py-1 text-xs font-medium",
          statusView.classes,
        )}
      >
        <StatusIcon
          className={cn("h-3.5 w-3.5 shrink-0", statusView.spin && "animate-spin")}
          aria-hidden="true"
        />
        <span className="font-semibold">{statusView.label}</span>
        {statusView.sublabel && (
          <span className="hidden font-mono text-[11px] opacity-90 sm:inline">
            {statusView.sublabel}
          </span>
        )}
      </div>
      <button
        type="button"
        onClick={() => {
          void refetch();
        }}
        disabled={isFetching}
        aria-label="Refresh backend readiness"
        className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700 disabled:opacity-50"
      >
        <RefreshCw className={cn("h-3.5 w-3.5", isFetching && "animate-spin")} aria-hidden="true" />
        <span className="sr-only">Refresh readiness</span>
      </button>
    </div>
  );
}
