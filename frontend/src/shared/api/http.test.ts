import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";
import { isApiError, parseRetryAfterSeconds } from "./errors";
import { fetchReadiness } from "./health";
import { createApiClient } from "./http";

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

describe("parseRetryAfterSeconds", () => {
  it("parses integer seconds and HTTP date headers accurately", () => {
    expect(parseRetryAfterSeconds("5")).toBe(5);
    expect(parseRetryAfterSeconds(" 12 ")).toBe(12);
    expect(parseRetryAfterSeconds(["7"])).toBe(7);
    expect(parseRetryAfterSeconds(null)).toBeNull();
    expect(parseRetryAfterSeconds("invalid")).toBeNull();

    const nowMs = Date.UTC(2026, 11, 11, 12, 0, 0);
    const futureDate = new Date(nowMs + 9_000).toUTCString();
    expect(parseRetryAfterSeconds(futureDate, nowMs)).toBe(9);
  });
});

describe("shared Axios client and normalized ApiError", () => {
  const client = createApiClient("http://localhost/api");

  it("normalizes 409 with Retry-After header as retryable_conflict", async () => {
    server.use(
      http.post("http://localhost/api/impact-runs", () =>
        HttpResponse.json(
          { detail: "idempotency key currently IN_PROGRESS" },
          { status: 409, headers: { "Retry-After": "5" } },
        ),
      ),
    );

    let captured: unknown;
    try {
      await client.post("/impact-runs", {});
    } catch (err: unknown) {
      captured = err;
    }

    expect(isApiError(captured)).toBe(true);
    if (isApiError(captured)) {
      expect(captured.status).toBe(409);
      expect(captured.kind).toBe("retryable_conflict");
      expect(captured.retryAfterSeconds).toBe(5);
      expect(captured.message).toContain("IN_PROGRESS");
    }
  });

  it("normalizes 409 without Retry-After as non-retryable conflict", async () => {
    server.use(
      http.post("http://localhost/api/ecos/ECO-1042@A/transitions", () =>
        HttpResponse.json({ detail: "W-02: pending findings remain" }, { status: 409 }),
      ),
    );

    let captured: unknown;
    try {
      await client.post("/ecos/ECO-1042@A/transitions", {});
    } catch (err: unknown) {
      captured = err;
    }

    expect(isApiError(captured)).toBe(true);
    if (isApiError(captured)) {
      expect(captured.kind).toBe("conflict");
      expect(captured.retryAfterSeconds).toBeNull();
      expect(captured.message).toBe("W-02: pending findings remain");
    }
  });

  it("normalizes 403 actor rejection and 422 string / string[] / Pydantic array details", async () => {
    server.use(
      http.post("http://localhost/api/reviews/links", () =>
        HttpResponse.json({ detail: "AI actor is prohibited" }, { status: 403 }),
      ),
      http.post("http://localhost/api/manifests/freeze", () =>
        HttpResponse.json({ detail: ["Missing PS document", "Invalid ECO ref"] }, { status: 422 }),
      ),
      http.post("http://localhost/api/graph/builds", () =>
        HttpResponse.json(
          { detail: [{ loc: ["body", "manifest_id"], msg: "String should match pattern", type: "string_pattern_mismatch" }] },
          { status: 422 },
        ),
      ),
    );

    await expect(client.post("/reviews/links", {})).rejects.toMatchObject({
      status: 403,
      kind: "unauthorized_actor",
      message: "AI actor is prohibited",
    });

    await expect(client.post("/manifests/freeze", {})).rejects.toMatchObject({
      status: 422,
      kind: "validation",
      messages: ["Missing PS document", "Invalid ECO ref"],
    });

    await expect(client.post("/graph/builds", {})).rejects.toMatchObject({
      status: 422,
      kind: "validation",
      messages: ["body.manifest_id: String should match pattern"],
    });
  });

  it("maps 503 readiness responses accurately for ready, unavailable, and shutting_down", async () => {
    server.use(
      http.get("http://localhost/api/health/ready", () =>
        HttpResponse.json({
          status: "ready",
          ready: true,
          checks: { postgres: "ok", neo4j: "ok" },
        }),
      ),
    );
    expect(await fetchReadiness(client)).toEqual({
      status: "ready",
      ready: true,
      checks: { postgres: "ok", neo4j: "ok" },
      shutdownTimedOut: false,
      message: "Backend and databases ready",
    });

    server.use(
      http.get("http://localhost/api/health/ready", () =>
        HttpResponse.json(
          { status: "unavailable", ready: false, checks: { postgres: "ok", neo4j: "unavailable" } },
          { status: 503 },
        ),
      ),
    );
    expect(await fetchReadiness(client)).toMatchObject({
      status: "unavailable",
      ready: false,
      checks: { postgres: "ok", neo4j: "unavailable" },
    });

    server.use(
      http.get("http://localhost/api/health/ready", () =>
        HttpResponse.json(
          { status: "shutting_down", ready: false, shutdown_timed_out: true },
          { status: 503 },
        ),
      ),
    );
    expect(await fetchReadiness(client)).toMatchObject({
      status: "shutting_down",
      ready: false,
      shutdownTimedOut: true,
    });
  });
});
