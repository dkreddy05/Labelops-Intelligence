import { AlertTriangle, Eye, OctagonAlert } from "lucide-react";
import type { Classification } from "@/shared/contracts/common";
import { cn } from "@/shared/lib/cn";

export interface ClassificationBadgeProps {
  classification: Classification;
  className?: string;
}

const CLASSIFICATION_STYLES: Record<
  Classification,
  {
    label: string;
    classes: string;
    Icon: typeof OctagonAlert;
  }
> = {
  MUST_CHANGE: {
    label: "MUST_CHANGE",
    classes: "border-rose-700 bg-rose-50 text-rose-900",
    Icon: OctagonAlert,
  },
  REVIEW_REQUIRED: {
    label: "REVIEW_REQUIRED",
    classes: "border-amber-700 bg-amber-50 text-amber-950",
    Icon: Eye,
  },
  UNMAPPED_GAP: {
    label: "UNMAPPED_GAP",
    classes: "border-violet-800 bg-violet-50 text-violet-950",
    Icon: AlertTriangle,
  },
};

export function ClassificationBadge({ classification, className }: ClassificationBadgeProps) {
  const { label, classes, Icon } = CLASSIFICATION_STYLES[classification];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-xs font-semibold",
        classes,
        className,
      )}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
