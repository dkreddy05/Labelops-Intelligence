import { describe, expect, it } from "vitest";
import {
  assertValidIdempotencyKey,
  createIdempotencyKey,
  isValidIdempotencyKey,
} from "./idempotency";

describe("idempotency helper", () => {
  it("generates keys conforming to backend printable ASCII constraints", () => {
    const key = createIdempotencyKey("eco 1042");
    expect(isValidIdempotencyKey(key)).toBe(true);
    expect(key.length).toBeGreaterThan(0);
    expect(key.length).toBeLessThanOrEqual(128);
    expect(assertValidIdempotencyKey(key)).toBe(key);
  });

  it("rejects empty, whitespace, control characters, and >128 length keys", () => {
    for (const bad of ["", " ", " key", "key ", "bad\nkey", "bad\tkey", "x".repeat(129)]) {
      expect(isValidIdempotencyKey(bad)).toBe(false);
      expect(() => assertValidIdempotencyKey(bad)).toThrow(/1-128 printable ASCII/);
    }
  });
});
