import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/shared/api/errors";
import type {
  BuildGraphRequest,
  CandidatesResponse,
  FreezeManifestRequest,
  GapsResponse,
  GraphBuildResponse,
  Manifest,
  ValidateSourceDocsResponse,
} from "@/shared/contracts/governance";
import type { ImpactRun, ValidatedChangeEvent } from "@/shared/contracts/impactRun";
import {
  buildGraph,
  freezeManifest,
  getBuildCandidates,
  getBuildGaps,
  getImpactRun,
  startImpactRun,
  validateSourceDocs,
} from "./impactEngineApi";

const MANIFEST_ID = "MAN-0123456789abcdef";
const BUILD_ID = `${MANIFEST_ID}/0.1.0`;
const ECO_HASH = "a".repeat(64);
const RUN_ID = "RUN-abcdef0123456789";

function makeSampleImpactRun(runId: string = RUN_ID): ImpactRun {
  return {
    run_id: runId,
    created_at: "2026-12-12T10:00:00Z",
    manifest_id: MANIFEST_ID,
    eco_ref: "ECO-1042@A",
    eco_content_hash: ECO_HASH,
    build_id: BUILD_ID,
    graph_checksum: `sha256:${"b".repeat(64)}`,
    src_rules_version: "SRC-RULES 1.0.0",
    impact_rules_version: "IMPACT-RULES 1.0.0",
    status_high_water_mark: 12,
    status_basis: [
      {
        evidence_ref: "DOC-001@A#SEC-1",
        document_status: "VERIFIED",
        effective_status: "VERIFIED",
        basis: "DOCUMENT",
        review_id: null,
      },
    ],
    change_lines: [
      {
        change_line: "CL-1",
        parameter: "dosage_warning",
        old_value: "old",
        new_value: "new",
        resolved_variant_keys: ["VAR-1"],
        evidence_ref: "ECO-1042@A#CL-1",
      },
    ],
    findings: [],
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
    disclaimer: "SYNTHETIC — NOT REAL DATA. Prototype report.",
  };
}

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

describe("impactEngineApi", () => {
  it("POST /source-docs/validate returns typed validation report and normalizes 503 shutting_down", async () => {
    const validResponse: ValidateSourceDocsResponse = {
      valid: true,
      ruleset_version: "SRC-RULES 1.0.0",
      errors: 0,
      gaps: 1,
      infos: 2,
      findings: [
        {
          rule: "V-05",
          severity: "GAP",
          subject: "SUB-1",
          message: "Gap noticed",
          gap_id: "GAP:V-05:SUB-1",
        },
      ],
    };

    server.use(
      http.post("/api/source-docs/validate", () => HttpResponse.json(validResponse)),
    );

    await expect(validateSourceDocs()).resolves.toEqual(validResponse);

    const parseErrorResponse: ValidateSourceDocsResponse = {
      valid: false,
      parse_findings: [
        {
          rule: "PARSE-01",
          severity: "ERROR",
          subject: "ps.yaml",
          message: "Malformed YAML",
        },
      ],
    };

    server.use(
      http.post("/api/source-docs/validate", () => HttpResponse.json(parseErrorResponse)),
    );

    await expect(validateSourceDocs()).resolves.toEqual(parseErrorResponse);

    server.use(
      http.post("/api/source-docs/validate", () =>
        HttpResponse.json({ detail: "application is shutting down" }, { status: 503 }),
      ),
    );

    await expect(validateSourceDocs()).rejects.toMatchObject({
      name: "ApiError",
      status: 503,
      kind: "shutting_down",
    });
  });

  it("POST /manifests/freeze sends FreezeManifestRequest and handles 200, 403, and 422", async () => {
    const requestPayload: FreezeManifestRequest = {
      frozen_by: "USR-SYN-03",
      frozen_by_role: "LABELING_LEAD",
    };
    const manifestResponse: Manifest = {
      manifest_id: MANIFEST_ID,
      ruleset_version: "SRC-RULES 1.0.0",
      entries: [
        {
          doc_ref: "PS-001@A",
          doc_id: "PS-001",
          revision: "A",
          doc_type: "PS",
          path: "source-docs/ps.yaml",
          sha256: ECO_HASH,
          status_at_freeze: "CONFIRMED",
        },
      ],
      frozen_at: "2026-12-12T10:00:00Z",
      frozen_by: "USR-SYN-03",
      synthetic: true,
      synthetic_notice: "SYNTHETIC — NOT REAL DATA",
    };

    let receivedBody: unknown = null;
    server.use(
      http.post("/api/manifests/freeze", async ({ request }) => {
        receivedBody = await request.json();
        return HttpResponse.json(manifestResponse);
      }),
    );

    await expect(freezeManifest(requestPayload)).resolves.toEqual(manifestResponse);
    expect(receivedBody).toEqual(requestPayload);

    server.use(
      http.post("/api/manifests/freeze", () =>
        HttpResponse.json({ detail: "AI actor cannot freeze manifest" }, { status: 403 }),
      ),
    );
    await expect(freezeManifest(requestPayload)).rejects.toMatchObject({
      status: 403,
      kind: "unauthorized_actor",
      message: "AI actor cannot freeze manifest",
    });

    server.use(
      http.post("/api/manifests/freeze", () =>
        HttpResponse.json({ detail: ["Missing required doc", "Bad YAML"] }, { status: 422 }),
      ),
    );
    await expect(freezeManifest(requestPayload)).rejects.toMatchObject({
      status: 422,
      kind: "validation",
      messages: ["Missing required doc", "Bad YAML"],
    });
  });

  it("POST /graph/builds sends BuildGraphRequest and preserves 404, 409 (with/without Retry-After), 422, and 503", async () => {
    const reqBody: BuildGraphRequest = { manifest_id: MANIFEST_ID };
    const buildResponse: GraphBuildResponse = {
      build_id: BUILD_ID,
      manifest_id: MANIFEST_ID,
      checksum: `sha256:${ECO_HASH}`,
      node_count: 42,
      rel_count: 77,
      outcome: "LOADED",
    };

    let receivedBody: unknown = null;
    server.use(
      http.post("/api/graph/builds", async ({ request }) => {
        receivedBody = await request.json();
        return HttpResponse.json(buildResponse);
      }),
    );

    await expect(buildGraph(reqBody)).resolves.toEqual(buildResponse);
    expect(receivedBody).toEqual(reqBody);

    server.use(
      http.post("/api/graph/builds", () =>
        HttpResponse.json({ detail: `manifest ${MANIFEST_ID} not found` }, { status: 404 }),
      ),
    );
    await expect(buildGraph(reqBody)).rejects.toMatchObject({
      status: 404,
      kind: "not_found",
    });

    server.use(
      http.post("/api/graph/builds", () =>
        HttpResponse.json(
          { detail: `graph build ${BUILD_ID} is currently LOADING` },
          { status: 409, headers: { "Retry-After": "5" } },
        ),
      ),
    );
    await expect(buildGraph(reqBody)).rejects.toMatchObject({
      status: 409,
      kind: "retryable_conflict",
      retryAfterSeconds: 5,
    });

    server.use(
      http.post("/api/graph/builds", () =>
        HttpResponse.json({ detail: "Incompatible loader version" }, { status: 409 }),
      ),
    );
    await expect(buildGraph(reqBody)).rejects.toMatchObject({
      status: 409,
      kind: "conflict",
      retryAfterSeconds: null,
    });

    server.use(
      http.post("/api/graph/builds", () =>
        HttpResponse.json({ detail: "Neo4j connection refused" }, { status: 503 }),
      ),
    );
    await expect(buildGraph(reqBody)).rejects.toMatchObject({
      status: 503,
      kind: "service_unavailable",
    });
  });

  it("POST /impact-runs validates Idempotency-Key client-side, sends exact header/payload, and maps 409/422/503", async () => {
    const event: ValidatedChangeEvent = {
      eco_ref: "ECO-1042@A",
      eco_content_hash: ECO_HASH,
      manifest_id: MANIFEST_ID,
    };
    const impactRun = makeSampleImpactRun();

    const handlerSpy = vi.fn();
    server.use(
      http.post("/api/impact-runs", async ({ request }) => {
        handlerSpy(request.headers.get("idempotency-key"), await request.json());
        return HttpResponse.json(impactRun);
      }),
    );

    await expect(startImpactRun(event, { idempotencyKey: "invalid key with spaces" })).rejects.toThrow(
      /Idempotency-Key must be 1-128 printable ASCII/,
    );
    await expect(startImpactRun(event, { idempotencyKey: "" })).rejects.toThrow(
      /Idempotency-Key must be 1-128 printable ASCII/,
    );
    expect(handlerSpy).not.toHaveBeenCalled();

    const result = await startImpactRun(event, { idempotencyKey: "impact-run-key-001" });
    expect(result).toEqual(impactRun);
    expect(handlerSpy).toHaveBeenCalledWith("impact-run-key-001", event);

    server.use(
      http.post("/api/impact-runs", () =>
        HttpResponse.json(
          { detail: "request with Idempotency-Key 'impact-run-key-001' is already in progress" },
          { status: 409, headers: { "Retry-After": "5" } },
        ),
      ),
    );
    await expect(
      startImpactRun(event, { idempotencyKey: "impact-run-key-001" }),
    ).rejects.toMatchObject({
      status: 409,
      kind: "retryable_conflict",
      retryAfterSeconds: 5,
    });

    server.use(
      http.post("/api/impact-runs", () =>
        HttpResponse.json(
          { detail: "Idempotency-Key 'impact-run-key-001' reused with a different request payload" },
          { status: 409 },
        ),
      ),
    );
    await expect(
      startImpactRun(event, { idempotencyKey: "impact-run-key-001" }),
    ).rejects.toMatchObject({
      status: 409,
      kind: "conflict",
      retryAfterSeconds: null,
    });

    server.use(
      http.post("/api/impact-runs", () =>
        HttpResponse.json(
          {
            detail: [
              {
                loc: ["body", "eco_content_hash"],
                msg: "String should match pattern '^[0-9a-f]{64}$'",
                type: "string_pattern_mismatch",
              },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    await expect(
      startImpactRun(event, { idempotencyKey: "impact-run-key-001" }),
    ).rejects.toMatchObject({
      status: 422,
      kind: "validation",
      validationErrors: [
        {
          loc: ["body", "eco_content_hash"],
          msg: "String should match pattern '^[0-9a-f]{64}$'",
          type: "string_pattern_mismatch",
        },
      ],
    });
  });

  it("GET /impact-runs/{run_id} encodes special characters in run_id and maps 404", async () => {
    const specialRunId = "RUN 123/A#v2";
    const impactRun = makeSampleImpactRun(specialRunId);
    let requestedPathname = "";

    server.use(
      http.get("/api/impact-runs/:runId", ({ request }) => {
        requestedPathname = new URL(request.url).pathname;
        return HttpResponse.json(impactRun);
      }),
    );

    await expect(getImpactRun(specialRunId)).resolves.toEqual(impactRun);
    expect(requestedPathname).toBe("/api/impact-runs/RUN%20123%2FA%23v2");

    server.use(
      http.get("/api/impact-runs/:runId", () =>
        HttpResponse.json({ detail: `impact run ${specialRunId} not found` }, { status: 404 }),
      ),
    );
    await expect(getImpactRun(specialRunId)).rejects.toMatchObject({
      status: 404,
      kind: "not_found",
    });
  });

  it("GET /graph/builds/{build_id:path}/candidates preserves / separators, encodes segments and eco_key, and maps errors", async () => {
    const complexBuildId = `${MANIFEST_ID}/0.1.0#beta`;
    const specialEcoKey = "ECO-1042@A & B";
    const candidatesResponse: CandidatesResponse = {
      eco: specialEcoKey,
      build_id: complexBuildId,
      notice: "SYNTHETIC — NOT REAL DATA",
      status_basis: "DOCUMENT",
      change_lines: [],
      candidates: [],
      excluded_links: [],
      gaps_in_scope: [],
      scope_keys: ["VAR-1"],
    };

    let capturedPathname = "";
    let capturedEcoKey: string | null = null;
    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/candidates", ({ request }) => {
        const parsed = new URL(request.url);
        capturedPathname = parsed.pathname;
        capturedEcoKey = parsed.searchParams.get("eco_key");
        return HttpResponse.json(candidatesResponse);
      }),
    );

    const res = await getBuildCandidates(complexBuildId, specialEcoKey);
    expect(res).toEqual(candidatesResponse);
    expect(capturedPathname).toBe(`/api/graph/builds/${MANIFEST_ID}/0.1.0%23beta/candidates`);
    expect(capturedEcoKey).toBe(specialEcoKey);

    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/candidates", () =>
        HttpResponse.json(
          { detail: "a build_id is required for every graph query" },
          { status: 400 },
        ),
      ),
    );
    await expect(getBuildCandidates(BUILD_ID, specialEcoKey)).rejects.toSatisfy(
      (err: unknown) => err instanceof ApiError && err.status === 400 && err.kind === "bad_request",
    );

    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/candidates", () =>
        HttpResponse.json(
          { detail: `graph build ${BUILD_ID} is currently LOADING` },
          { status: 409, headers: { "Retry-After": "5" } },
        ),
      ),
    );
    await expect(getBuildCandidates(BUILD_ID, specialEcoKey)).rejects.toMatchObject({
      status: 409,
      kind: "retryable_conflict",
      retryAfterSeconds: 5,
    });
  });

  it("GET /graph/builds/{build_id:path}/gaps preserves / separators, parses gaps, and maps 404/409/503", async () => {
    const gapsResponse: GapsResponse = {
      build_id: BUILD_ID,
      gaps: [
        {
          gap_id: "GAP:V-10:SUB-1",
          rule: "V-10",
          subject: "SUB-1",
          subject_keys: ["KEY-1"],
        },
      ],
    };

    let capturedPathname = "";
    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/gaps", ({ request }) => {
        capturedPathname = new URL(request.url).pathname;
        return HttpResponse.json(gapsResponse);
      }),
    );

    await expect(getBuildGaps(BUILD_ID)).resolves.toEqual(gapsResponse);
    expect(capturedPathname).toBe(`/api/graph/builds/${MANIFEST_ID}/0.1.0/gaps`);

    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/gaps", () =>
        HttpResponse.json(
          { detail: `graph build ${BUILD_ID} is not COMPLETE (outcome=FAILED)` },
          { status: 409 },
        ),
      ),
    );
    await expect(getBuildGaps(BUILD_ID)).rejects.toMatchObject({
      status: 409,
      kind: "conflict",
      retryAfterSeconds: null,
    });

    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/gaps", () =>
        HttpResponse.json({ detail: "Neo4j unavailable: timeout" }, { status: 503 }),
      ),
    );
    await expect(getBuildGaps(BUILD_ID)).rejects.toMatchObject({
      status: 503,
      kind: "service_unavailable",
    });
  });
});
