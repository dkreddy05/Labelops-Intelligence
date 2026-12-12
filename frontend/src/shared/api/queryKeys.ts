import type { ModuleName } from "@/shared/contracts/common";

export const queryKeys = {
  health: ["system", "health"] as const,
  readiness: ["system", "readiness"] as const,
  impactRun: (runId: string) => ["impact-runs", runId] as const,
  impactRunView: (runId: string, module: ModuleName) =>
    ["impact-runs", runId, "views", module] as const,
  buildCandidates: (buildId: string, ecoKey: string) =>
    ["graph", "builds", buildId, "candidates", ecoKey] as const,
  buildGaps: (buildId: string) => ["graph", "builds", buildId, "gaps"] as const,
};
