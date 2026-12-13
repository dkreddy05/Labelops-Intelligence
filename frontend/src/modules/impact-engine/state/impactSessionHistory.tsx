import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import type { ImpactRun } from "@/shared/contracts/impactRun";

export interface ImpactSessionEntry {
  runId: string;
  ecoRef: string;
  ecoContentHash: string;
  manifestId: string;
  buildId: string;
  createdAt: string;
  findingCount: number;
  synthetic: boolean;
}

export interface ImpactSessionHistoryContextValue {
  entries: readonly ImpactSessionEntry[];
  recordRun: (run: ImpactRun) => void;
  clearHistory: () => void;
}

const ImpactSessionHistoryContext = createContext<ImpactSessionHistoryContextValue | null>(null);

function toSessionEntry(run: ImpactRun): ImpactSessionEntry {
  return {
    runId: run.run_id,
    ecoRef: run.eco_ref,
    ecoContentHash: run.eco_content_hash,
    manifestId: run.manifest_id,
    buildId: run.build_id,
    createdAt: run.created_at,
    findingCount: run.findings.length,
    synthetic: run.synthetic,
  };
}

export interface ImpactSessionHistoryProviderProps {
  children: ReactNode;
}

/**
 * Ephemeral in-memory session history for ImpactRuns observed during the current browser session.
 * Never persists entries to localStorage, sessionStorage, IndexedDB, or cookies.
 */
export function ImpactSessionHistoryProvider({ children }: ImpactSessionHistoryProviderProps) {
  const [entries, setEntries] = useState<readonly ImpactSessionEntry[]>([]);

  const recordRun = useCallback((run: ImpactRun) => {
    setEntries((prev) => {
      if (prev.some((existing) => existing.runId === run.run_id)) {
        return prev;
      }
      return [toSessionEntry(run), ...prev];
    });
  }, []);

  const clearHistory = useCallback(() => {
    setEntries([]);
  }, []);

  const value = useMemo<ImpactSessionHistoryContextValue>(
    () => ({
      entries,
      recordRun,
      clearHistory,
    }),
    [entries, recordRun, clearHistory],
  );

  return (
    <ImpactSessionHistoryContext.Provider value={value}>
      {children}
    </ImpactSessionHistoryContext.Provider>
  );
}

export function useImpactSessionHistory(): ImpactSessionHistoryContextValue {
  const ctx = useContext(ImpactSessionHistoryContext);
  if (!ctx) {
    throw new Error(
      "useImpactSessionHistory must be used within ImpactSessionHistoryProvider",
    );
  }
  return ctx;
}
