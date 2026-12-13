import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError } from "@/shared/api/errors";
import { queryKeys } from "@/shared/api/queryKeys";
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
import type { ImpactRun } from "@/shared/contracts/impactRun";
import {
  buildGraph,
  freezeManifest,
  getBuildCandidates,
  getBuildGaps,
  getImpactRun,
  transitionEco,
  validateSourceDocs,
} from "../api/impactEngineApi";

export const CANDIDATES_STALE_TIME_MS = 30_000;

export function useValidateSourceDocsMutation() {
  return useMutation<ValidateSourceDocsResponse, ApiError>({
    mutationFn: () => validateSourceDocs(),
    retry: false,
  });
}

export function useFreezeManifestMutation() {
  return useMutation<Manifest, ApiError, FreezeManifestRequest>({
    mutationFn: (payload) => freezeManifest(payload),
    retry: false,
  });
}

export function useBuildGraphMutation() {
  return useMutation<GraphBuildResponse, ApiError, BuildGraphRequest>({
    mutationFn: (payload) => buildGraph(payload),
    retry: false,
  });
}

export interface TransitionEcoVariables {
  ecoRef: string;
  payload: EcoTransitionRequest;
}

export function useTransitionEcoMutation() {
  return useMutation<EcoTransitionResponse, ApiError, TransitionEcoVariables>({
    mutationFn: ({ ecoRef, payload }) => transitionEco(ecoRef, payload),
    retry: false,
  });
}

export function useImpactRunQuery(runId: string) {
  const normalizedRunId = runId.trim();

  return useQuery<ImpactRun, ApiError>({
    queryKey: queryKeys.impactRun(normalizedRunId),
    queryFn: () => getImpactRun(normalizedRunId),
    enabled: normalizedRunId.length > 0,
    staleTime: Infinity,
    gcTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnMount: false,
  });
}

export function useBuildCandidatesQuery(buildId: string, ecoKey: string) {
  const normalizedBuildId = buildId.trim();
  const normalizedEcoKey = ecoKey.trim();

  return useQuery<CandidatesResponse, ApiError>({
    queryKey: queryKeys.buildCandidates(normalizedBuildId, normalizedEcoKey),
    queryFn: () => getBuildCandidates(normalizedBuildId, normalizedEcoKey),
    enabled: normalizedBuildId.length > 0 && normalizedEcoKey.length > 0,
    staleTime: CANDIDATES_STALE_TIME_MS,
  });
}

export function useBuildGapsQuery(buildId: string) {
  const normalizedBuildId = buildId.trim();

  return useQuery<GapsResponse, ApiError>({
    queryKey: queryKeys.buildGaps(normalizedBuildId),
    queryFn: () => getBuildGaps(normalizedBuildId),
    enabled: normalizedBuildId.length > 0,
    staleTime: Infinity,
  });
}
