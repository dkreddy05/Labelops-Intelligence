export const SYNTHETIC_NOTICE = "SYNTHETIC — NOT REAL DATA" as const;

export type ModuleName = "authoring" | "compliance" | "translation" | "artwork" | "workflow";

export type Classification = "MUST_CHANGE" | "REVIEW_REQUIRED" | "UNMAPPED_GAP";

export type EffectiveStatus = "VERIFIED" | "UNVERIFIED" | "REJECTED";

export type ReviewStatusBasis = "DOCUMENT" | "REVIEW";

export type RequirementSourceStatus = "SYNTHETIC_PLACEHOLDER" | "CONFIRMED";

export type FindingDecisionType = "ACCEPTED" | "ACTIONED" | "DEFERRED" | "DISPUTED";

export type CcbDecisionType = "APPROVED" | "REJECTED";

export type EcoState =
  | "PROPOSED"
  | "UNDER_IMPACT_ASSESSMENT"
  | "APPROVED"
  | "REJECTED"
  | "IMPLEMENTED"
  | "CANCELLED";

export function isAiSuggestedOrigin(origin: string | null | undefined): boolean {
  return typeof origin === "string" && origin.trim().toUpperCase() === "AI_SUGGESTED";
}
