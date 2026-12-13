import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { ReactNode } from "react";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/shared/api/errors";
import { queryKeys } from "@/shared/api/queryKeys";
import type {
  CandidatesResponse,
  GapsResponse,
  GraphBuildResponse,
  Manifest,
  ValidateSourceDocsResponse,
} from "@/shared/contracts/governance";
import type { ImpactRun } from "@/shared/contracts/impactRun";
import {
  useBuildCandidatesQuery,
  useBuildGapsQuery,
  useBuildGraphMutation,
  useFreezeManifestMutation,
  useImpactRunQuery,
  useValidateSourceDocsMutation,
} from "./impactEngineQueries";

const MANIFEST_ID = "MAN-0123456789abcdef";
const BUILD_ID = `${MANIFEST_ID}/0.1.0`;
const RUN_ID = "RUN-abcdef0123456789";
const ECO_HASH = "a".repeat(64);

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
    status_high_water_mark: 1,
    status_basis: [],
    change_lines: [],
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
    scope_keys: [],
    synthetic: true,
    disclaimer: "SYNTHETIC — NOT REAL DATA",
  };
}

function createTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        refetchOnWindowFocus: false,
      },
      mutations: {
        retry: 2,
      },
    },
  });
}

function createWrapper(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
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

describe("impactEngineQueries", () => {
  it("runs validation, manifest freeze, and graph build mutations without retries", async () => {
    const validateRes: ValidateSourceDocsResponse = {
      valid: true,
      ruleset_version: "SRC-RULES 1.0.0",
      errors: 0,
      gaps: 0,
      infos: 1,
      findings: [],
    };
    const manifestRes: Manifest = {
      manifest_id: MANIFEST_ID,
      ruleset_version: "SRC-RULES 1.0.0",
      entries: [],
      frozen_at: "2026-12-12T10:00:00Z",
      frozen_by: "USR-SYN-03",
      synthetic: true,
      synthetic_notice: "SYNTHETIC — NOT REAL DATA",
    };
    const buildRes: GraphBuildResponse = {
      build_id: BUILD_ID,
      manifest_id: MANIFEST_ID,
      checksum: `sha256:${ECO_HASH}`,
      node_count: 10,
      rel_count: 20,
      outcome: "LOADED",
    };

    server.use(
      http.post("/api/source-docs/validate", () => HttpResponse.json(validateRes)),
      http.post("/api/manifests/freeze", () => HttpResponse.json(manifestRes)),
      http.post("/api/graph/builds", () => HttpResponse.json(buildRes)),
    );

    const client = createTestQueryClient();
    const wrapper = createWrapper(client);

    const { result: validateHook } = renderHook(() => useValidateSourceDocsMutation(), { wrapper });
    const { result: freezeHook } = renderHook(() => useFreezeManifestMutation(), { wrapper });
    const { result: buildHook } = renderHook(() => useBuildGraphMutation(), { wrapper });

    await expect(validateHook.current.mutateAsync()).resolves.toEqual(validateRes);
    await expect(
      freezeHook.current.mutateAsync({ frozen_by: "USR-SYN-03", frozen_by_role: "LABELING_LEAD" }),
    ).resolves.toEqual(manifestRes);
    await expect(
      buildHook.current.mutateAsync({ manifest_id: MANIFEST_ID }),
    ).resolves.toEqual(buildRes);

    // Ensure 503 mutations do not auto-retry (hit count stays 1).
    let buildHits = 0;
    server.use(
      http.post("/api/graph/builds", () => {
        buildHits += 1;
        return HttpResponse.json({ detail: "Neo4j unavailable" }, { status: 503 });
      }),
    );

    await expect(buildHook.current.mutateAsync({ manifest_id: MANIFEST_ID })).rejects.toMatchObject({
      status: 503,
      kind: "service_unavailable",
    });
    expect(buildHits).toBe(1);
  });

  it("caches ImpactRun detail with infinite staleTime/gcTime, serves seeded cache without fetching, and skips remount refetches", async () => {
    let fetchCount = 0;
    const run = makeSampleImpactRun();

    server.use(
      http.get("/api/impact-runs/:runId", () => {
        fetchCount += 1;
        return HttpResponse.json(run);
      }),
    );

    const client = createTestQueryClient();
    const wrapper = createWrapper(client);

    const first = renderHook(() => useImpactRunQuery(RUN_ID), { wrapper });
    await waitFor(() => {
      expect(first.result.current.data).toEqual(run);
    });
    expect(fetchCount).toBe(1);

    const entry = client.getQueryCache().find({ queryKey: queryKeys.impactRun(RUN_ID) });
    expect(entry).toBeDefined();
    expect(entry?.observers[0]?.options.staleTime).toBe(Infinity);
    expect(entry?.options.gcTime).toBe(Infinity);

    first.unmount();

    // Remounting reads the immutable cache without triggering another GET.
    const second = renderHook(() => useImpactRunQuery(RUN_ID), { wrapper });
    expect(second.result.current.data).toEqual(run);
    expect(fetchCount).toBe(1);

    // Pre-seeded run_id serves immediately with 0 HTTP requests.
    const seededId = "RUN-seeded0000000001";
    const seededRun = makeSampleImpactRun(seededId);
    client.setQueryData(queryKeys.impactRun(seededId), seededRun);

    const third = renderHook(() => useImpactRunQuery(seededId), { wrapper });
    expect(third.result.current.data).toEqual(seededRun);
    expect(fetchCount).toBe(1);
  });

  it("caches graph gaps with staleTime=Infinity and skips refetch on remount", async () => {
    let gapHits = 0;
    const gapsRes: GapsResponse = {
      build_id: BUILD_ID,
      gaps: [{ gap_id: "GAP:V-10:SUB-1", rule: "V-10", subject: "SUB-1", subject_keys: ["K-1"] }],
    };

    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/gaps", () => {
        gapHits += 1;
        return HttpResponse.json(gapsRes);
      }),
    );

    const client = createTestQueryClient();
    const wrapper = createWrapper(client);

    const first = renderHook(() => useBuildGapsQuery(BUILD_ID), { wrapper });
    await waitFor(() => {
      expect(first.result.current.data).toEqual(gapsRes);
    });
    expect(gapHits).toBe(1);

    const entry = client.getQueryCache().find({ queryKey: queryKeys.buildGaps(BUILD_ID) });
    expect(entry?.observers[0]?.options.staleTime).toBe(Infinity);

    first.unmount();
    const second = renderHook(() => useBuildGapsQuery(BUILD_ID), { wrapper });
    expect(second.result.current.data).toEqual(gapsRes);
    expect(gapHits).toBe(1);
  });

  it("caches candidates with 30-second staleTime and refreshes only once stale", async () => {
    let candidateHits = 0;
    const candidatesRes: CandidatesResponse = {
      eco: "ECO-1042@A",
      build_id: BUILD_ID,
      notice: "SYNTHETIC — NOT REAL DATA",
      status_basis: "DOCUMENT",
      change_lines: [],
      candidates: [],
      excluded_links: [],
      gaps_in_scope: [],
      scope_keys: ["VAR-1"],
    };

    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/candidates", () => {
        candidateHits += 1;
        return HttpResponse.json(candidatesRes);
      }),
    );

    const client = createTestQueryClient();
    const wrapper = createWrapper(client);

    let nowMs = 1_000_000;
    const dateNowSpy = vi.spyOn(Date, "now").mockImplementation(() => nowMs);
    try {
      const first = renderHook(() => useBuildCandidatesQuery(BUILD_ID, "ECO-1042@A"), { wrapper });
      await waitFor(() => {
        expect(first.result.current.data).toEqual(candidatesRes);
      });
      expect(candidateHits).toBe(1);

      const entry = client
        .getQueryCache()
        .find({ queryKey: queryKeys.buildCandidates(BUILD_ID, "ECO-1042@A") });
      expect(entry?.observers[0]?.options.staleTime).toBe(30_000);

      first.unmount();

      // Within 30s -> served from cache without refetch.
      nowMs += 10_000;
      const second = renderHook(() => useBuildCandidatesQuery(BUILD_ID, "ECO-1042@A"), {
        wrapper,
      });
      expect(second.result.current.data).toEqual(candidatesRes);
      expect(candidateHits).toBe(1);
      second.unmount();

      // Past 30s -> stale, triggers refetch on mount.
      nowMs += 25_000;
      renderHook(() => useBuildCandidatesQuery(BUILD_ID, "ECO-1042@A"), { wrapper });
      await waitFor(() => {
        expect(candidateHits).toBe(2);
      });
    } finally {
      dateNowSpy.mockRestore();
    }
  });

  it("disables queries when required identifiers are blank and issues zero HTTP calls", () => {
    const requestSpy = vi.fn();
    server.use(
      http.all("*", ({ request }) => {
        requestSpy(request.url);
        return HttpResponse.json({});
      }),
    );

    const client = createTestQueryClient();
    const wrapper = createWrapper(client);

    function BlankProbe() {
      const r1 = useImpactRunQuery("   ");
      const r2 = useBuildCandidatesQuery("", "ECO-1042@A");
      const r3 = useBuildCandidatesQuery(BUILD_ID, " ");
      const r4 = useBuildGapsQuery("");
      return (
        <div
          data-status={`${r1.fetchStatus}:${r2.fetchStatus}:${r3.fetchStatus}:${r4.fetchStatus}`}
        />
      );
    }

    const { container } = render(<BlankProbe />, { wrapper });
    expect(container.firstChild).toHaveAttribute("data-status", "idle:idle:idle:idle");
    expect(requestSpy).not.toHaveBeenCalled();
  });

  it("propagates normalized ApiError values cleanly from queries", async () => {
    let hit409 = 0;
    server.use(
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/gaps", () => {
        hit409 += 1;
        return HttpResponse.json(
          { detail: "graph build is currently LOADING" },
          { status: 409, headers: { "Retry-After": "5" } },
        );
      }),
      http.get("/api/impact-runs/:runId", () =>
        HttpResponse.json({ detail: "impact run RUN-MISSING not found" }, { status: 404 }),
      ),
      http.get("/api/graph/builds/:manifestSeg/:versionSeg/candidates", () =>
        HttpResponse.json({ detail: "Neo4j unavailable" }, { status: 503 }),
      ),
    );

    const client = createTestQueryClient();
    const wrapper = createWrapper(client);

    const gapsHook = renderHook(() => useBuildGapsQuery(BUILD_ID), { wrapper });
    await waitFor(() => {
      expect(gapsHook.result.current.isError).toBe(true);
    });
    expect(gapsHook.result.current.error).toBeInstanceOf(ApiError);
    expect(gapsHook.result.current.error?.kind).toBe("retryable_conflict");
    expect(gapsHook.result.current.error?.retryAfterSeconds).toBe(5);
    expect(hit409).toBe(1);

    const runHook = renderHook(() => useImpactRunQuery("RUN-MISSING"), { wrapper });
    await waitFor(() => {
      expect(runHook.result.current.isError).toBe(true);
    });
    expect(runHook.result.current.error).toBeInstanceOf(ApiError);
    expect(runHook.result.current.error?.status).toBe(404);
    expect(runHook.result.current.error?.kind).toBe("not_found");

    const candHook = renderHook(() => useBuildCandidatesQuery(BUILD_ID, "ECO-1042@A"), {
      wrapper,
    });
    await waitFor(() => {
      expect(candHook.result.current.isError).toBe(true);
    });
    expect(candHook.result.current.error).toBeInstanceOf(ApiError);
    expect(candHook.result.current.error?.status).toBe(503);
    expect(candHook.result.current.error?.kind).toBe("service_unavailable");
  });
});
