import { FileCheck2, FlaskConical } from "lucide-react";
import { cn } from "@/shared/lib/cn";

export interface SourceStatusBadgeProps {
  sourceStatus: string;
  className?: string;
}

/**
 * Keeps SYNTHETIC_PLACEHOLDER visually and textually distinct from CONFIRMED requirements.
 */
export function SourceStatusBadge({ sourceStatus, className }: SourceStatusBadgeProps) {
  const normalized = sourceStatus.trim().toUpperCase();
  const isConfirmed = normalized === "CONFIRMED";

  if (isConfirmed) {
    return (
      <span
        className={cn(
          "inline-flex items-center gap-1.5 rounded border border-emerald-800 bg-emerald-50 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-950",
          className,
        )}
      >
        <FileCheck2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>CONFIRMED</span>
      </span>
    );
  }

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded border border-amber-800 bg-amber-50 px-2 py-0.5 font-mono text-xs font-semibold text-amber-950",
        className,
      )}
    >
      <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{normalized || "SYNTHETIC_PLACEHOLDER"} (Non-regulatory)</span>
    </span>
  );
}
