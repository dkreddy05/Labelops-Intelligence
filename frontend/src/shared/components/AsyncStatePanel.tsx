import { AlertCircle, Clock, Inbox, Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { isApiError } from "@/shared/api/errors";

export interface AsyncStatePanelProps {
  isLoading?: boolean;
  error?: unknown;
  isEmpty?: boolean;
  loadingLabel?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  onRetry?: () => void;
  children?: ReactNode;
}

export function AsyncStatePanel({
  isLoading = false,
  error = null,
  isEmpty = false,
  loadingLabel = "Loading from LabelOps API...",
  emptyTitle = "No records selected",
  emptyDescription = "Enter or select an active record once data workflows are enabled.",
  onRetry,
  children,
}: AsyncStatePanelProps) {
  if (isLoading) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex items-center gap-2 rounded-md border border-slate-200 bg-white p-4 text-sm text-slate-700"
      >
        <Loader2 className="h-4 w-4 animate-spin text-sky-700" aria-hidden="true" />
        <span>{loadingLabel}</span>
      </div>
    );
  }

  if (error) {
    const apiErr = isApiError(error) ? error : null;
    const summary = apiErr
      ? apiErr.message
      : error instanceof Error
        ? error.message
        : "Unexpected request failure";

    return (
      <div
        role="alert"
        className="rounded-md border border-rose-300 bg-rose-50 p-4 text-sm text-rose-950"
      >
        <div className="flex items-start gap-2.5">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-700" aria-hidden="true" />
          <div className="min-w-0 flex-1 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2 font-semibold">
              <span>API Error</span>
              {apiErr?.status !== null && apiErr?.status !== undefined && (
                <span className="rounded border border-rose-400 bg-white px-1.5 py-0.5 font-mono text-xs">
                  HTTP {String(apiErr.status)} · {apiErr.kind}
                </span>
              )}
              {apiErr?.retryAfterSeconds !== null && apiErr?.retryAfterSeconds !== undefined && (
                <span className="inline-flex items-center gap-1 rounded border border-amber-500 bg-amber-50 px-1.5 py-0.5 font-mono text-xs text-amber-950">
                  <Clock className="h-3 w-3" aria-hidden="true" />
                  Retry-After: {String(apiErr.retryAfterSeconds)}s
                </span>
              )}
            </div>
            <p>{summary}</p>
            {apiErr && apiErr.messages.length > 1 && (
              <ul className="list-disc pl-5 text-xs">
                {apiErr.messages.slice(1).map((msg, idx) => (
                  <li key={`${String(idx)}-${msg}`}>{msg}</li>
                ))}
              </ul>
            )}
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="mt-2 inline-flex items-center rounded border border-rose-700 bg-white px-2.5 py-1 text-xs font-semibold text-rose-900 hover:bg-rose-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700"
              >
                Retry request
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  if (isEmpty) {
    return (
      <div className="flex flex-col items-start gap-1 rounded-md border border-dashed border-slate-300 bg-slate-50 p-5 text-sm text-slate-700">
        <div className="flex items-center gap-2 font-semibold text-slate-900">
          <Inbox className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <span>{emptyTitle}</span>
        </div>
        <p className="text-slate-600">{emptyDescription}</p>
      </div>
    );
  }

  return <>{children}</>;
}
