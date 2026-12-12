import { describe, expect, it } from "vitest";
import { parsePublicEnv } from "./env";

describe("parsePublicEnv", () => {
  it("defaults safely to /api and synthetic mode", () => {
    expect(parsePublicEnv({})).toEqual({
      VITE_API_BASE_URL: "/api",
      VITE_APP_MODE: "synthetic",
    });
  });

  it("accepts explicit relative path and http URLs", () => {
    expect(parsePublicEnv({ VITE_API_BASE_URL: "/api", VITE_APP_MODE: "synthetic" })).toEqual({
      VITE_API_BASE_URL: "/api",
      VITE_APP_MODE: "synthetic",
    });
    expect(parsePublicEnv({ VITE_API_BASE_URL: "http://127.0.0.1:8000" }).VITE_API_BASE_URL).toBe(
      "http://127.0.0.1:8000",
    );
  });

  it("rejects empty or invalid API base URLs", () => {
    expect(() => parsePublicEnv({ VITE_API_BASE_URL: "   " })).toThrow();
    expect(() => parsePublicEnv({ VITE_API_BASE_URL: "ftp://bad.example" })).toThrow();
  });

  it("rejects sensitive VITE_* secret environment variables", () => {
    expect(() => parsePublicEnv({ VITE_DATABASE_URL: "postgresql://secret" })).toThrow(
      /Refusing to expose sensitive configuration/,
    );
    expect(() => parsePublicEnv({ VITE_NEO4J_PASSWORD: "pw" })).toThrow(
      /Refusing to expose sensitive configuration/,
    );
  });
});
