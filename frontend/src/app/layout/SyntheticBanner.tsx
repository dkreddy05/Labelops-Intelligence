import { FlaskConical } from "lucide-react";
import { SYNTHETIC_NOTICE } from "@/shared/contracts/common";

export function SyntheticBanner() {
  return (
    <div
      role="region"
      aria-label="Synthetic data warning"
      className="border-b border-amber-400 bg-amber-100 px-4 py-1.5 text-xs font-medium text-amber-950"
    >
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 font-mono font-bold tracking-wide">
          <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{SYNTHETIC_NOTICE}</span>
        </span>
        <span>
          Prototype traceability workbench — not approved for clinical or production regulatory use.
        </span>
      </div>
    </div>
  );
}
