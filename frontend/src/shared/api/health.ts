import { useQuery } from "@tanstack/react-query";
import type { AxiosInstance } from "axios";
import type { HealthResponse, ReadinessChecks, ReadinessResponse } from "@/shared/contracts/governance";
import { isApiError } from "./errors";
import { apiClient } from "./http";
import { queryKeys } from "./queryKeys";

export interface ReadinessSnapshot {
  status: "ready" | "unavailable" | "shutting_down" | "unreachable";
  ready: boolean;
  checks: ReadinessChecks | null;
  shutdownTimedOut: boolean;
  message: string;
}

export async function fetchHealth(client: AxiosInstance = apiClient): Promise<HealthResponse> {
  const response = await client.get<HealthResponse>("/health");
  return response.data;
}

function mapResponseToSnapshot(payload: ReadinessResponse): ReadinessSnapshot {
  if (payload.status === "ready") {
    return {
      status: "ready",
      ready: true,
      checks: payload.checks,
      shutdownTimedOut: false,
      message: "Backend and databases ready",
    };
  }
  if (payload.status === "shutting_down") {
    return {
      status: "shutting_down",
      ready: false,
      checks: null,
      shutdownTimedOut: Boolean(payload.shutdown_timed_out),
      message: payload.shutdown_timed_out
        ? "Backend shutting down (grace expired)"
        : "Backend shutting down",
    };
  }
  return {
    status: "unavailable",
    ready: false,
    checks: payload.checks ?? null,
    shutdownTimedOut: false,
    message: "Backend dependencies unavailable",
  };
}

export async function fetchReadiness(
  client: AxiosInstance = apiClient,
): Promise<ReadinessSnapshot> {
  try {
    const response = await client.get<ReadinessResponse>("/health/ready");
    return mapResponseToSnapshot(response.data);
  } catch (error: unknown) {
    if (isApiError(error) && error.status === 503 && error.readinessPayload) {
      return mapResponseToSnapshot(error.readinessPayload);
    }
    const fallbackMsg = isApiError(error) ? error.message : "Backend readiness endpoint unreachable";
    return {
      status: "unreachable",
      ready: false,
      checks: null,
      shutdownTimedOut: false,
      message: fallbackMsg,
    };
  }
}

export function useReadinessQuery() {
  return useQuery({
    queryKey: queryKeys.readiness,
    queryFn: () => fetchReadiness(),
    refetchInterval: 15_000,
    retry: false,
  });
}
