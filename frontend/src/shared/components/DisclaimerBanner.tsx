import { ShieldAlert } from "lucide-react";

export interface DisclaimerBannerProps {
  disclaimer: string | null | undefined;
  synthetic?: boolean;
}

/**
 * Renders the exact backend D12 disclaimer verbatim whenever an ImpactRun or view provides it.
 */
export function DisclaimerBanner({ disclaimer, synthetic }: DisclaimerBannerProps) {
  if (!disclaimer || !disclaimer.trim()) {
    return null;
  }

  return (
    <section
      aria-label="Backend Impact Report Disclaimer"
      className="rounded-md border border-amber-400 bg-amber-50 px-4 py-3 text-sm text-amber-950"
    >
      <div className="flex items-start gap-2.5">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-800" aria-hidden="true" />
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2 font-semibold">
            <span>Backend Impact Report Disclaimer (D12)</span>
            {synthetic !== undefined && (
              <span className="rounded border border-amber-500 bg-white px-1.5 py-0.5 font-mono text-xs font-medium text-amber-900">
                synthetic={String(synthetic)}
              </span>
            )}
          </div>
          <p className="leading-relaxed">{disclaimer}</p>
        </div>
      </div>
    </section>
  );
}
