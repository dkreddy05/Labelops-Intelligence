import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { ActorContext, type ActorContextValue } from "@/shared/context/actorAttribution";
import type {
  CandidatesResponse,
  GapsResponse,
  GraphBuildResponse,
  Manifest,
  ValidateSourceDocsResponse,
} from "@/shared/contracts/governance";
import type { ImpactRun } from "@/shared/contracts/impactRun";
import { ImpactEngineWorkspacePage } from "./ImpactEngineWorkspacePage";
import { ImpactRunDetailPage } from "./ImpactRunDetailPage";
import { ImpactSessionHistoryProvider } from "../state/impactSessionHistory";

const MANIFEST_ID = "MAN-ce8cb2aedaa7c8fa";
const BUILD_ID = `${MANIFEST_ID}/0.1.0`;
const ECO_HASH = "d3dce273111b4de29b9636bca60f9be91852511cb3df3bd7c622177bbb1bc0c6";
const RUN_ID = "RUN-demo000000000001";

const SAMPLE_RUN: ImpactRun = {
  run_id: RUN_ID,
  created_at: "2026-12-12T12:00:00Z",
  manifest_id: MANIFEST_ID,
  eco_ref: "ECO-1042@A",
  eco_content_hash: ECO_HASH,
  build_id: BUILD_ID,
  graph_checksum: `sha256:${"a".repeat(64)}`,
  src_rules_version: "SRC-RULES 1.0.0",
  impact_rules_version: "IMPACT-RULES 1.0.0",
  status_high_water_mark: 0,
  status_basis: [],
  change_lines: [],
  findings: [
    {
      finding_id: "F-001",
      classification: "MUST_CHANGE",
      subject_key: "CF3018:LE-010",
      subject_label: "Sterilization Symbol",
      link_key: "CF3018:LE-010/DF-01",
      evidence_ref: "LCS-CF3018@B#LE-010/DF-01",
      derivation_type: "CONDITIONAL",
      effective_status: "VERIFIED",
      status_basis: "DOCUMENT",
      proposed_content: "SYM-SYN-STERILE-R",
      label_revisions: ["CF3018:LBL-CARTON-001/REV-C"],
      artwork_refs: [],
      configurations: ["CF3018:CFG-001"],
      markets: ["REF:MKT-US"],
      languages: ["REF:LANG-en"],
      packaging: ["REF:PKG-CARTON"],
      trace_rows: [
        {
          row: "ROW-001",
          requirement: "REQ-SYN-001",
          market: "MKT-US",
          status_at_release: "VERIFIED",
          effective_status: "VERIFIED",
          status_basis: "DOCUMENT",
          source_status: "SYNTHETIC_PLACEHOLDER",
          source: "SRC-SYN-001",
          evidence_ref: "RTM-CF3018@A#ROW-001",
        },
      ],
      trace_warnings: [],
      unconfigured_applicable_markets: [],
      non_applicable_config_markets: [],
      evidence_path: ["CF3018:PARAM-STERIL-METHOD", "CF3018:LE-010"],
    },
    {
      finding_id: "F-002",
      classification: "UNMAPPED_GAP",
      subject_key: "CF3018:GAP-001",
      subject_label: "Unmapped IFU Element",
      link_key: null,
      evidence_ref: "RTM-CF3018@A#ROW-099",
      derivation_type: null,
      effective_status: "UNVERIFIED",
      status_basis: "DOCUMENT",
      proposed_content: null,
      label_revisions: [],
      artwork_refs: [],
      configurations: [],
      markets: ["REF:MKT-EU"],
      languages: ["REF:LANG-de"],
      packaging: [],
      trace_rows: [],
      trace_warnings: [],
      unconfigured_applicable_markets: [],
      non_applicable_config_markets: [],
      evidence_path: [],
    },
  ],
  excluded_links: [
    {
      link_key: "CF3018:LE-099/DF-09",
      element: "CF3018:LE-099",
      evidence_ref: "LCS-CF3018@B#LE-099/DF-09",
      status_at_release: "UNVERIFIED",
      effective_status: "UNVERIFIED",
      status_basis: "DOCUMENT",
      origin: "AI_SUGGESTED",
      rationale: "Not verified by human reviewer",
    },
  ],
  declared_vs_computed: {
    declared_elements: ["CF3018:LE-010"],
    computed_elements: ["CF3018:LE-010", "CF3018:GAP-001"],
    matched: ["CF3018:LE-010"],
    declared_only: [],
    computed_additional: ["CF3018:GAP-001"],
  },
  validation_summary: {
    freeze_gaps: [],
    runtime_gaps: [],
    in_scope_gaps: [],
    out_of_scope_gaps: [],
    info_notes: ["Baseline synthetic check"],
  },
  scope_keys: ["CF3018:CFG-001"],
  synthetic: true,
  disclaimer:
    "SYNTHETIC — NOT REAL DATA. Impact Engine reports documented traceability links and does not replace human engineering/regulatory review.",
};

const server = setupServer();

beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
});

afterEach(() => {
  server.resetHandlers();
});

afterAll(() => {
  server.close();
});

function renderWorkspace(actor: { actorId: string; actorRole: string } | null = {
  actorId: "USR-SYN-03",
  actorRole: "LABELING_LEAD",
}) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  const actorValue: ActorContextValue = {
    attribution: actor,
    setAttribution: vi.fn(),
    isAuthenticated: false,
    attributionMode: "prototype-client-supplied-audit-attribution",
  };
  return render(
    <QueryClientProvider client={client}>
      <ActorContext.Provider value={actorValue}>
        <ImpactSessionHistoryProvider>
          <MemoryRouter initialEntries={["/impact-engine"]}>
            <Routes>
              <Route path="/impact-engine" element={<ImpactEngineWorkspacePage />} />
              <Route path="/impact-engine/runs/:runId" element={<ImpactRunDetailPage />} />
            </Routes>
          </MemoryRouter>
        </ImpactSessionHistoryProvider>
      </ActorContext.Provider>
    </QueryClientProvider>,
  );
}

describe("ImpactEngineWorkspacePage end-to-end prototype pipeline", () => {
  it("executes Validate -> Freeze -> Build -> ECO Transition -> ImpactRun -> Report & Diagnostics without browser storage", async () => {
    const storageSpy = vi.spyOn(Storage.prototype, "setItem");
    const user = userEvent.setup();

    const validateRes: ValidateSourceDocsResponse = {
      valid: true,
      ruleset_version: "SRC-RULES 1.0.0",
      errors: 0,
      gaps: 0,
      infos: 1,
      findings: [
        {
          rule: "V-INFO",
          severity: "INFO",
          subject: "ECO-1042@A",
          message: "All source docs parsed cleanly",
          gap_id: null,
        },
      ],
    };
    const manifestRes: Manifest = {
      manifest_id: MANIFEST_ID,
      ruleset_version: "SRC-RULES 1.0.0",
      entries: [
        {
          doc_ref: "ECO-1042@A",
          doc_id: "ECO-1042",
          revision: "A",
          doc_type: "ECO",
          path: "source-docs/ECO-1042@A.yaml",
          sha256: ECO_HASH,
          status_at_freeze: "RELEASED",
        },
      ],
      frozen_at: "2026-12-12T12:00:00Z",
      frozen_by: "USR-SYN-03",
      synthetic: true,
      synthetic_notice: "SYNTHETIC — NOT REAL DATA",
    };
    const buildRes: GraphBuildResponse = {
      build_id: BUILD_ID,
      manifest_id: MANIFEST_ID,
      checksum: `sha256:${"a".repeat(64)}`,
      node_count: 55,
      rel_count: 90,
      outcome: "LOADED",
    };
    const gapsRes: GapsResponse = {
      build_id: BUILD_ID,
      gaps: [{ gap_id: "GAP:V-10:SUB-1", rule: "V-10", subject: "SUB-1", subject_keys: ["K-1"] }],
    };
    const candidatesRes: CandidatesResponse = {
      eco: "ECO-1042",
      build_id: BUILD_ID,
      notice: "SYNTHETIC — NOT REAL DATA",
      status_basis: "DOCUMENT",
      change_lines: [],
      candidates: [
        {
          element: "CF3018:LE-010",
          name: "Sterilization Symbol",
          link_key: "CF3018:LE-010/DF-01",
          evidence_ref: "LCS-CF3018@B#LE-010/DF-01",
          derivation_type: "CONDITIONAL",
          status_at_release: "VERIFIED",
          origin: "DOCUMENT",
          proposed_content: "SYM-SYN-STERILE-R",
          label_revisions: ["CF3018:LBL-CARTON-001/REV-C"],
          configurations: ["CF3018:CFG-001"],
          markets: ["MKT-US"],
          languages: ["en"],
          packaging: ["PKG-CARTON"],
          trace_rows: [],
        },
      ],
      excluded_links: [],
      gaps_in_scope: [],
      scope_keys: ["CF3018:CFG-001"],
    };

    const seenKeys: string[] = [];
    let getRunHits = 0;

    server.use(
      http.post("/api/source-docs/validate", () => HttpResponse.json(validateRes)),
      http.post("/api/manifests/freeze", () => HttpResponse.json(manifestRes)),
      http.post("/api/graph/builds", () => HttpResponse.json(buildRes)),
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/gaps", () =>
        HttpResponse.json(gapsRes),
      ),
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/candidates", () =>
        HttpResponse.json(candidatesRes),
      ),
      http.post("/api/ecos/:ecoRef/transitions", async ({ request }) => {
        const body = (await request.json()) as { to_state: string };
        return HttpResponse.json({
          transition_id: body.to_state === "PROPOSED" ? 1 : 2,
          eco_ref: "ECO-1042@A",
          to_state: body.to_state,
        });
      }),
      http.post("/api/impact-runs", ({ request }) => {
        seenKeys.push(request.headers.get("idempotency-key") ?? "");
        return HttpResponse.json(SAMPLE_RUN);
      }),
      http.get("/api/impact-runs/:runId", () => {
        getRunHits += 1;
        return HttpResponse.json(SAMPLE_RUN);
      }),
    );

    try {
      renderWorkspace();

      // Step 1: Validate
      await user.click(screen.getByRole("button", { name: "Validate Source Documents" }));
      expect(await screen.findByText("VALID")).toBeVisible();
      expect(screen.getByText("All source docs parsed cleanly")).toBeVisible();

      // Step 2: Freeze Manifest (populates manifest_id, eco_ref, eco_content_hash)
      await user.click(screen.getByRole("button", { name: "Freeze Manifest" }));
      expect(await screen.findByText(MANIFEST_ID)).toBeVisible();
      expect(screen.getByLabelText("ECO Content Hash (SHA-256)")).toHaveValue(ECO_HASH);

      // Step 3: Build Graph + P1 Diagnostics
      await user.click(screen.getByRole("button", { name: "Build Graph" }));
      expect(await screen.findByText("LOADED")).toBeVisible();
      expect(screen.getByText(BUILD_ID)).toBeVisible();

      await user.click(screen.getByRole("button", { name: "Inspect Candidates & Gaps" }));
      expect(await screen.findByText("V-10")).toBeVisible();
      expect(screen.getByText("CF3018:LE-010")).toBeVisible();

      // Step 3b: Governed ECO Transitions
      await user.click(screen.getByRole("button", { name: "1. Transition to PROPOSED" }));
      expect(await screen.findByText(/Transition #1 recorded/i)).toBeVisible();
      await user.click(
        screen.getByRole("button", { name: "2. Transition to UNDER_IMPACT_ASSESSMENT" }),
      );
      expect(await screen.findByText(/Transition #2 recorded/i)).toBeVisible();

      // Step 4 & 5: Execute Impact Run & Inspect Report
      await user.click(screen.getByRole("button", { name: "Execute Impact Run" }));
      expect(await screen.findByText(SAMPLE_RUN.disclaimer)).toBeVisible();
      expect(screen.getByText("F-001")).toBeVisible();
      expect(screen.getByText("F-002")).toBeVisible();
      expect(screen.getByText("AI_SUGGESTED (Not Verified)")).toBeVisible();
      expect(screen.getByText(/Computed Additional \(Undeclared\) \(1\)/)).toBeVisible();
      expect(seenKeys).toHaveLength(1);
      expect(seenKeys[0]).toMatch(/^impact-run-/);

      // Navigate to standalone detail route using seeded cache (0 GET requests)
      await user.click(screen.getByRole("link", { name: "Open Route" }));
      expect(await screen.findByRole("heading", { name: "ImpactRun Detail View" })).toBeVisible();
      await waitFor(() => {
        expect(screen.getByText("F-001")).toBeVisible();
      });
      expect(getRunHits).toBe(0);
      expect(storageSpy).not.toHaveBeenCalled();
    } finally {
      storageSpy.mockRestore();
    }
  });

  it("prompts for human attribution when actor is null and surfaces real backend 409 ECO precondition errors", async () => {
    server.use(
      http.post("/api/impact-runs", () =>
        HttpResponse.json(
          { detail: "ECO ECO-1042@A workflow state is None; expected UNDER_IMPACT_ASSESSMENT" },
          { status: 409 },
        ),
      ),
    );

    const user = userEvent.setup();
    renderWorkspace(null);

    expect(
      screen.getByText(/Select an unauthenticated prototype actor via the header/i),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Freeze Manifest" })).toBeDisabled();

    const step4 = screen.getByRole("region", { name: "Step 4: Execute Impact Run" });
    await user.type(within(step4).getByLabelText("Manifest ID"), MANIFEST_ID);
    await user.type(within(step4).getByLabelText("ECO Content Hash (SHA-256)"), ECO_HASH);
    await user.click(within(step4).getByRole("button", { name: "Execute Impact Run" }));

    expect(
      await screen.findByText(
        "ECO ECO-1042@A workflow state is None; expected UNDER_IMPACT_ASSESSMENT",
      ),
    ).toBeVisible();
  });
});
