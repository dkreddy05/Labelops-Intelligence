import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ClassificationBadge } from "./ClassificationBadge";
import { DisclaimerBanner } from "./DisclaimerBanner";
import { SourceStatusBadge } from "./SourceStatusBadge";
import { VerificationBadge } from "./VerificationBadge";

describe("accessible regulatory and classification badges", () => {
  it("renders backend D12 disclaimer verbatim only when provided", () => {
    const { container, rerender } = render(<DisclaimerBanner disclaimer={null} />);
    expect(container).toBeEmptyDOMElement();

    const exactDisclaimer =
      "SYNTHETIC — NOT REAL DATA. Findings report documented traceability links; humans authorize approvals.";
    rerender(<DisclaimerBanner disclaimer={exactDisclaimer} synthetic />);
    expect(screen.getByRole("region", { name: "Backend Impact Report Disclaimer" })).toBeVisible();
    expect(screen.getByText(exactDisclaimer)).toBeVisible();
    expect(screen.getByText("synthetic=true")).toBeVisible();
  });

  it("keeps SYNTHETIC_PLACEHOLDER distinct from CONFIRMED", () => {
    render(
      <div>
        <SourceStatusBadge sourceStatus="SYNTHETIC_PLACEHOLDER" />
        <SourceStatusBadge sourceStatus="CONFIRMED" />
      </div>,
    );
    expect(screen.getByText("SYNTHETIC_PLACEHOLDER (Non-regulatory)")).toBeVisible();
    expect(screen.getByText("CONFIRMED")).toBeVisible();
  });

  it("never conflates AI_SUGGESTED with VERIFIED and explicitly labels UNMAPPED_GAP", () => {
    render(
      <div>
        <VerificationBadge effectiveStatus="UNVERIFIED" origin="AI_SUGGESTED" statusBasis="DOCUMENT" />
        <ClassificationBadge classification="UNMAPPED_GAP" />
        <ClassificationBadge classification="MUST_CHANGE" />
      </div>,
    );
    expect(screen.getByText("UNVERIFIED")).toBeVisible();
    expect(screen.getByText("AI_SUGGESTED (Not Verified)")).toBeVisible();
    expect(screen.getByText("basis:DOCUMENT")).toBeVisible();
    expect(screen.getByText("UNMAPPED_GAP")).toBeVisible();
    expect(screen.getByText("MUST_CHANGE")).toBeVisible();
  });
});
