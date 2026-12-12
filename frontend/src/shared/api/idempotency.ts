/**
 * Matches backend _IDEMPOTENCY_KEY_RE: 1-128 printable ASCII chars without whitespace or control chars.
 */
const IDEMPOTENCY_KEY_PATTERN = /^[\x21-\x7e]{1,128}$/;

export function isValidIdempotencyKey(key: string): boolean {
  return IDEMPOTENCY_KEY_PATTERN.test(key);
}

export function assertValidIdempotencyKey(key: string): string {
  if (!isValidIdempotencyKey(key)) {
    throw new Error(
      "Idempotency-Key must be 1-128 printable ASCII characters without whitespace or control chars",
    );
  }
  return key;
}

function sanitizePrefix(prefix: string): string {
  const cleaned = prefix.replace(/[^\x21-\x7e]/g, "-").slice(0, 32);
  return cleaned.length > 0 ? cleaned : "run";
}

export function createIdempotencyKey(prefix: string = "impact-run"): string {
  const safePrefix = sanitizePrefix(prefix);
  const rawToken =
    typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.randomUUID === "function"
      ? globalThis.crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  const candidate = `${safePrefix}-${rawToken}`.slice(0, 128);
  return assertValidIdempotencyKey(candidate);
}
