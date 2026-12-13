import type { AxiosInstance } from "axios";
import { apiClient } from "@/shared/api/http";
import { assertValidIdempotencyKey } from "@/shared/api/idempotency";
import type {
  BuildGraphRequest,
  CandidatesResponse,
  EcoTransitionRequest,
  EcoTransitionResponse,
  FreezeManifestRequest,
  GapsResponse,
  GraphBuildResponse,
  Manifest,
  ValidateSourceDocsResponse,
} from "@/shared/contracts/governance";
import type { ImpactRun, ValidatedChangeEvent } from "@/shared/contracts/impactRun";

/**
 * Extended per-request timeout constants for backend operations that load or traverse Neo4j.
 * Global apiClient timeout (15_000 ms) remains unmodified.
 */
export const GRAPH_BUILD_TIMEOUT_MS = 60_000;
export const IMPACT_RUN_TIMEOUT_MS = 60_000;

export interface StartImpactRunOptions {
  idempotencyKey: string;
}

/**
 * Encode each slash-delimited build_id segment independently while preserving `/`
 * separators required by FastAPI's `/graph/builds/{build_id:path}/...` routes.
 */
function encodeBuildPath(buildId: string): string {
  return buildId.split("/").map(encodeURIComponent).join("/");
}

export async function validateSourceDocs(
  client: AxiosInstance = apiClient,
): Promise<ValidateSourceDocsResponse> {
  const response = await client.post<ValidateSourceDocsResponse>("/source-docs/validate");
  return response.data;
}

export async function freezeManifest(
  payload: FreezeManifestRequest,
  client: AxiosInstance = apiClient,
): Promise<Manifest> {
  const response = await client.post<Manifest>("/manifests/freeze", payload);
  return response.data;
}

export async function buildGraph(
  payload: BuildGraphRequest,
  client: AxiosInstance = apiClient,
): Promise<GraphBuildResponse> {
  const response = await client.post<GraphBuildResponse>("/graph/builds", payload, {
    timeout: GRAPH_BUILD_TIMEOUT_MS,
  });
  return response.data;
}

export async function startImpactRun(
  payload: ValidatedChangeEvent,
  options: StartImpactRunOptions,
  client: AxiosInstance = apiClient,
): Promise<ImpactRun> {
  const validatedKey = assertValidIdempotencyKey(options.idempotencyKey);
  const response = await client.post<ImpactRun>("/impact-runs", payload, {
    timeout: IMPACT_RUN_TIMEOUT_MS,
    headers: {
      "Idempotency-Key": validatedKey,
    },
  });
  return response.data;
}

export async function getImpactRun(
  runId: string,
  client: AxiosInstance = apiClient,
): Promise<ImpactRun> {
  const response = await client.get<ImpactRun>(`/impact-runs/${encodeURIComponent(runId)}`);
  return response.data;
}

export async function getBuildCandidates(
  buildId: string,
  ecoKey: string,
  client: AxiosInstance = apiClient,
): Promise<CandidatesResponse> {
  const response = await client.get<CandidatesResponse>(
    `/graph/builds/${encodeBuildPath(buildId)}/candidates`,
    {
      params: { eco_key: ecoKey },
    },
  );
  return response.data;
}

export async function getBuildGaps(
  buildId: string,
  client: AxiosInstance = apiClient,
): Promise<GapsResponse> {
  const response = await client.get<GapsResponse>(
    `/graph/builds/${encodeBuildPath(buildId)}/gaps`,
  );
  return response.data;
}

export async function transitionEco(
  ecoRef: string,
  payload: EcoTransitionRequest,
  client: AxiosInstance = apiClient,
): Promise<EcoTransitionResponse> {
  const response = await client.post<EcoTransitionResponse>(
    `/ecos/${encodeURIComponent(ecoRef)}/transitions`,
    payload,
  );
  return response.data;
}
