export const MODULE_PATHS = {
  impactEngine: "/impact-engine",
  impactRunDetail: "/impact-engine/runs/:runId",
  impactRunAlias: "/impact-runs/:runId",
  authoring: "/authoring",
  compliance: "/compliance",
  translation: "/translation",
  artworkVerification: "/artwork-verification",
  workflow: "/workflow",
} as const;

export function impactRunPath(runId: string): string {
  return `${MODULE_PATHS.impactEngine}/runs/${encodeURIComponent(runId)}`;
}
