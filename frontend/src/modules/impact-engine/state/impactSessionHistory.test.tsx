import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ImpactRun } from "@/shared/contracts/impactRun";
import {
  ImpactSessionHistoryProvider,
  useImpactSessionHistory,
} from "./impactSessionHistory";

const MANIFEST_ID = "MAN-0123456789abcdef";
const BUILD_ID = `${MANIFEST_ID}/0.1.0`;
const ECO_HASH = "a".repeat(64);

function makeImpactRun(overrides: Partial<ImpactRun> = {}): ImpactRun {
  return {
    run_id: "RUN-1111111111111111",
    created_at: "2026-12-12T10:00:00Z",
    manifest_id: MANIFEST_ID,
    eco_ref: "ECO-1042@A",
    eco_content_hash: ECO_HASH,
    build_id: BUILD_ID,
    graph_checksum: `sha256:${"b".repeat(64)}`,
    src_rules_version: "SRC-RULES 1.0.0",
    impact_rules_version: "IMPACT-RULES 1.0.0",
    status_high_water_mark: 1,
    status_basis: [],
    change_lines: [],
    findings: [
      {
        finding_id: "F-1",
        classification: "MUST_CHANGE",
        subject_key: "EL-1",
        subject_label: "Dosage",
        link_key: "L-1",
        evidence_ref: "DOC-1@A#S1",
        derivation_type: "DIRECT",
        effective_status: "VERIFIED",
        status_basis: "DOCUMENT",
        proposed_content: "Updated text",
        label_revisions: ["LBL-1"],
        artwork_refs: [],
        configurations: [],
        markets: ["US"],
        languages: ["en"],
        packaging: [],
        trace_rows: [],
        trace_warnings: [],
        unconfigured_applicable_markets: [],
        non_applicable_config_markets: [],
        evidence_path: ["EL-1"],
      },
    ],
    excluded_links: [],
    declared_vs_computed: {
      declared_elements: [],
      computed_elements: [],
      matched: [],
      declared_only: [],
      computed_additional: [],
    },
    validation_summary: {
      freeze_gaps: [],
      runtime_gaps: [],
      in_scope_gaps: [],
      out_of_scope_gaps: [],
      info_notes: [],
    },
    scope_keys: ["VAR-1"],
    synthetic: true,
    disclaimer: "SYNTHETIC — NOT REAL DATA",
    ...overrides,
  };
}

function SessionProbe() {
  const { entries, recordRun, clearHistory } = useImpactSessionHistory();

  return (
    <div>
      <span data-testid="entry-count">{String(entries.length)}</span>
      <ul data-testid="entry-list">
        {entries.map((entry) => (
          <li key={entry.runId}>
            {`${entry.runId}|${entry.ecoRef}|${String(entry.findingCount)}|${String(entry.synthetic)}`}
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={() => {
          recordRun(makeImpactRun());
        }}
      >
        Record Run 1
      </button>
      <button
        type="button"
        onClick={() => {
          recordRun(
            makeImpactRun({
              run_id: "RUN-2222222222222222",
              created_at: "2026-12-12T10:05:00Z",
              findings: [],
            }),
          );
        }}
      >
        Record Run 2 Same ECO
      </button>
      <button
        type="button"
        onClick={() => {
          clearHistory();
        }}
      >
        Clear History
      </button>
    </div>
  );
}

describe("impactSessionHistory", () => {
  it("throws when useImpactSessionHistory is called outside ImpactSessionHistoryProvider", () => {
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    try {
      expect(() => render(<SessionProbe />)).toThrow(
        "useImpactSessionHistory must be used within ImpactSessionHistoryProvider",
      );
    } finally {
      consoleSpy.mockRestore();
    }
  });

  it("records newest-first entries, deduplicates runId replays, separates distinct runs for same ECO, clears history, and writes nothing to browser storage", async () => {
    const storageSpy = vi.spyOn(Storage.prototype, "setItem");
    const user = userEvent.setup();

    try {
      render(
        <ImpactSessionHistoryProvider>
          <SessionProbe />
        </ImpactSessionHistoryProvider>,
      );

      expect(screen.getByTestId("entry-count")).toHaveTextContent("0");

      await user.click(screen.getByRole("button", { name: "Record Run 1" }));
      expect(screen.getByTestId("entry-count")).toHaveTextContent("1");
      expect(screen.getAllByRole("listitem").map((el) => el.textContent)).toEqual([
        "RUN-1111111111111111|ECO-1042@A|1|true",
      ]);

      // Distinct run_id for the same ECO is recorded separately and placed newest-first.
      await user.click(screen.getByRole("button", { name: "Record Run 2 Same ECO" }));
      expect(screen.getByTestId("entry-count")).toHaveTextContent("2");
      expect(screen.getAllByRole("listitem").map((el) => el.textContent)).toEqual([
        "RUN-2222222222222222|ECO-1042@A|0|true",
        "RUN-1111111111111111|ECO-1042@A|1|true",
      ]);

      // Replay of existing run_id does not add a duplicate entry.
      await user.click(screen.getByRole("button", { name: "Record Run 1" }));
      expect(screen.getByTestId("entry-count")).toHaveTextContent("2");
      expect(screen.getAllByRole("listitem").map((el) => el.textContent)).toEqual([
        "RUN-2222222222222222|ECO-1042@A|0|true",
        "RUN-1111111111111111|ECO-1042@A|1|true",
      ]);

      await user.click(screen.getByRole("button", { name: "Clear History" }));
      expect(screen.getByTestId("entry-count")).toHaveTextContent("0");
      expect(storageSpy).not.toHaveBeenCalled();
    } finally {
      storageSpy.mockRestore();
    }
  });
});
