import { Ban, Bot, CheckCircle2, HelpCircle } from "lucide-react";
import { isAiSuggestedOrigin, type ReviewStatusBasis } from "@/shared/contracts/common";
import { cn } from "@/shared/lib/cn";

export interface VerificationBadgeProps {
  effectiveStatus: string | null | undefined;
  origin?: string | null;
  statusBasis?: ReviewStatusBasis | null;
  className?: string;
}

export function VerificationBadge({
  effectiveStatus,
  origin,
  statusBasis,
  className,
}: VerificationBadgeProps) {
  const normalized = (effectiveStatus ?? "UNVERIFIED").trim().toUpperCase();
  const aiSuggested = isAiSuggestedOrigin(origin);

  const statusMeta =
    normalized === "VERIFIED"
      ? {
          label: "VERIFIED",
          classes: "border-emerald-800 bg-emerald-50 text-emerald-950",
          Icon: CheckCircle2,
        }
      : normalized === "REJECTED"
        ? {
            label: "REJECTED",
            classes: "border-slate-700 bg-slate-100 text-slate-900",
            Icon: Ban,
          }
        : {
            label: normalized || "UNVERIFIED",
            classes: "border-amber-800 bg-amber-50 text-amber-950",
            Icon: HelpCircle,
          };

  const StatusIcon = statusMeta.Icon;

  return (
    <span className={cn("inline-flex flex-wrap items-center gap-1.5", className)}>
      <span
        className={cn(
          "inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-xs font-semibold",
          statusMeta.classes,
        )}
      >
        <StatusIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{statusMeta.label}</span>
      </span>

      {aiSuggested && (
        <span className="inline-flex items-center gap-1 rounded border border-sky-800 bg-sky-50 px-2 py-0.5 font-mono text-xs font-semibold text-sky-950">
          <Bot className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>AI_SUGGESTED (Not Verified)</span>
        </span>
      )}

      {statusBasis && (
        <span className="rounded border border-slate-400 bg-white px-1.5 py-0.5 font-mono text-xs text-slate-700">
          basis:{statusBasis}
        </span>
      )}
    </span>
  );
}
