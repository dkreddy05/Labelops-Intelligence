import axios from "axios";
import type { ReadinessChecks, ReadinessResponse } from "@/shared/contracts/governance";

export type ApiErrorKind =
  | "bad_request"
  | "unauthorized_actor"
  | "not_found"
  | "conflict"
  | "retryable_conflict"
  | "validation"
  | "shutting_down"
  | "service_unavailable"
  | "network"
  | "unknown";

export interface FastApiValidationItem {
  loc?: Array<string | number>;
  msg: string;
  type?: string;
}

export interface ApiErrorOptions {
  status: number | null;
  kind: ApiErrorKind;
  message: string;
  messages: string[];
  retryAfterSeconds: number | null;
  validationErrors: FastApiValidationItem[];
  shutdownTimedOut: boolean;
  checks: ReadinessChecks | null;
  rawDetail: unknown;
  readinessPayload: ReadinessResponse | null;
}

export class ApiError extends Error {
  readonly status: number | null;
  readonly kind: ApiErrorKind;
  readonly messages: string[];
  readonly retryAfterSeconds: number | null;
  readonly validationErrors: FastApiValidationItem[];
  readonly shutdownTimedOut: boolean;
  readonly checks: ReadinessChecks | null;
  readonly rawDetail: unknown;
  readonly readinessPayload: ReadinessResponse | null;

  constructor(options: ApiErrorOptions) {
    super(options.message);
    this.name = "ApiError";
    this.status = options.status;
    this.kind = options.kind;
    this.messages = options.messages;
    this.retryAfterSeconds = options.retryAfterSeconds;
    this.validationErrors = options.validationErrors;
    this.shutdownTimedOut = options.shutdownTimedOut;
    this.checks = options.checks;
    this.rawDetail = options.rawDetail;
    this.readinessPayload = options.readinessPayload;
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError;
}

/**
 * Parse an HTTP Retry-After header (delta-seconds or IMF-fixdate) into bounded non-negative seconds.
 */
export function parseRetryAfterSeconds(headerValue: unknown, nowMs: number = Date.now()): number | null {
  if (typeof headerValue === "number") {
    return Number.isFinite(headerValue) && headerValue >= 0 ? headerValue : null;
  }
  if (Array.isArray(headerValue)) {
    return headerValue.length > 0 ? parseRetryAfterSeconds(headerValue[0], nowMs) : null;
  }
  if (typeof headerValue !== "string") {
    return null;
  }
  const trimmed = headerValue.trim();
  if (!trimmed) {
    return null;
  }
  if (/^\d+$/.test(trimmed)) {
    const parsed = Number.parseInt(trimmed, 10);
    return Number.isSafeInteger(parsed) && parsed >= 0 ? parsed : null;
  }
  const parsedDateMs = Date.parse(trimmed);
  if (Number.isNaN(parsedDateMs)) {
    return null;
  }
  return Math.max(0, Math.ceil((parsedDateMs - nowMs) / 1000));
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isReadinessChecks(value: unknown): value is ReadinessChecks {
  return (
    isRecord(value) &&
    (value.postgres === "ok" || value.postgres === "unavailable") &&
    (value.neo4j === "ok" || value.neo4j === "unavailable")
  );
}

function parseReadinessPayload(data: unknown): ReadinessResponse | null {
  if (!isRecord(data) || typeof data.ready !== "boolean") {
    return null;
  }
  if (data.status === "ready" && data.ready && isReadinessChecks(data.checks)) {
    return { status: "ready", ready: true, checks: data.checks };
  }
  if (data.status === "shutting_down" && !data.ready) {
    return {
      status: "shutting_down",
      ready: false,
      ...(typeof data.shutdown_timed_out === "boolean"
        ? { shutdown_timed_out: data.shutdown_timed_out }
        : {}),
    };
  }
  if (data.status === "unavailable" && !data.ready) {
    return {
      status: "unavailable",
      ready: false,
      ...(isReadinessChecks(data.checks) ? { checks: data.checks } : {}),
    };
  }
  return null;
}

function extractMessagesAndValidation(detail: unknown): {
  messages: string[];
  validationErrors: FastApiValidationItem[];
} {
  if (typeof detail === "string") {
    const trimmed = detail.trim();
    return { messages: trimmed ? [trimmed] : [], validationErrors: [] };
  }
  if (Array.isArray(detail)) {
    const messages: string[] = [];
    const validationErrors: FastApiValidationItem[] = [];
    for (const item of detail) {
      if (typeof item === "string") {
        if (item.trim()) {
          messages.push(item.trim());
        }
      } else if (isRecord(item) && typeof item.msg === "string") {
        const loc = Array.isArray(item.loc)
          ? item.loc.filter((part): part is string | number => typeof part === "string" || typeof part === "number")
          : undefined;
        const type = typeof item.type === "string" ? item.type : undefined;
        validationErrors.push({
          ...(loc !== undefined ? { loc } : {}),
          msg: item.msg,
          ...(type !== undefined ? { type } : {}),
        });
        const prefix = loc && loc.length > 0 ? `${loc.join(".")}: ` : "";
        messages.push(`${prefix}${item.msg}`);
      }
    }
    return { messages, validationErrors };
  }
  return { messages: [], validationErrors: [] };
}

function readHeaderCaseInsensitive(headers: unknown, targetName: string): unknown {
  if (!isRecord(headers)) {
    return undefined;
  }
  const lowerTarget = targetName.toLowerCase();
  for (const [key, val] of Object.entries(headers)) {
    if (key.toLowerCase() === lowerTarget) {
      return val;
    }
  }
  return undefined;
}

export function normalizeAxiosError(error: unknown): ApiError {
  if (isApiError(error)) {
    return error;
  }
  if (!axios.isAxiosError<unknown>(error)) {
    const msg = error instanceof Error ? error.message : "Unexpected client error";
    return new ApiError({
      status: null,
      kind: "unknown",
      message: msg,
      messages: [msg],
      retryAfterSeconds: null,
      validationErrors: [],
      shutdownTimedOut: false,
      checks: null,
      rawDetail: error,
      readinessPayload: null,
    });
  }

  if (!error.response) {
    const msg = error.message || "Unable to reach the LabelOps API";
    return new ApiError({
      status: null,
      kind: "network",
      message: msg,
      messages: [msg],
      retryAfterSeconds: null,
      validationErrors: [],
      shutdownTimedOut: false,
      checks: null,
      rawDetail: null,
      readinessPayload: null,
    });
  }

  const { status, data, headers } = error.response;
  const retryAfterSeconds = parseRetryAfterSeconds(readHeaderCaseInsensitive(headers, "retry-after"));
  const readinessPayload = parseReadinessPayload(data);
  const rawDetail = isRecord(data) && "detail" in data ? data.detail : data;
  const { messages, validationErrors } = extractMessagesAndValidation(rawDetail);

  let kind: ApiErrorKind = "unknown";
  let defaultMessage = `Request failed with status ${String(status)}`;

  const shutdownTimedOut =
    readinessPayload !== null &&
    readinessPayload.status === "shutting_down" &&
    Boolean(readinessPayload.shutdown_timed_out);

  switch (status) {
    case 400:
      kind = "bad_request";
      defaultMessage = "Bad request";
      break;
    case 403:
      kind = "unauthorized_actor";
      defaultMessage = "Actor or role authorization rejected";
      break;
    case 404:
      kind = "not_found";
      defaultMessage = "Requested resource was not found";
      break;
    case 409:
      kind = retryAfterSeconds !== null ? "retryable_conflict" : "conflict";
      defaultMessage =
        retryAfterSeconds !== null
          ? `Operation is currently in progress; retry after ${String(retryAfterSeconds)}s`
          : "Workflow or data integrity conflict";
      break;
    case 422:
      kind = "validation";
      defaultMessage = "Request validation failed";
      break;
    case 503: {
      const detailText = typeof rawDetail === "string" ? rawDetail.toLowerCase() : "";
      if (readinessPayload?.status === "shutting_down" || detailText.includes("shutting down")) {
        kind = "shutting_down";
        defaultMessage = shutdownTimedOut
          ? "Application is shutting down (drain grace expired)"
          : "Application is shutting down";
      } else {
        kind = "service_unavailable";
        defaultMessage = "Backend service or dependency is unavailable";
      }
      break;
    }
    default:
      kind = "unknown";
  }

  const finalMessages = messages.length > 0 ? messages : [defaultMessage];
  return new ApiError({
    status,
    kind,
    message: finalMessages[0] ?? defaultMessage,
    messages: finalMessages,
    retryAfterSeconds,
    validationErrors,
    shutdownTimedOut,
    checks:
      readinessPayload && "checks" in readinessPayload && readinessPayload.checks
        ? readinessPayload.checks
        : null,
    rawDetail,
    readinessPayload,
  });
}
