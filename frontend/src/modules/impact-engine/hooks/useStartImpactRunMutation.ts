import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";
import type { ApiError } from "@/shared/api/errors";
import { createIdempotencyKey } from "@/shared/api/idempotency";
import { queryKeys } from "@/shared/api/queryKeys";
import type { ImpactRun, ValidatedChangeEvent } from "@/shared/contracts/impactRun";
import { startImpactRun } from "../api/impactEngineApi";
import { useImpactSessionHistory } from "../state/impactSessionHistory";

interface ActiveIdempotencySlot {
  signature: string;
  key: string;
}

function eventSignature(event: ValidatedChangeEvent): string {
  return JSON.stringify({
    eco_ref: event.eco_ref,
    eco_content_hash: event.eco_content_hash,
    manifest_id: event.manifest_id,
  });
}

function isRetryableFailure(error: ApiError): boolean {
  return (
    error.kind === "retryable_conflict" ||
    error.kind === "service_unavailable" ||
    error.kind === "shutting_down" ||
    error.kind === "network"
  );
}

/**
 * ImpactRun submission hook with safe Idempotency-Key reuse across retryable failures,
 * key rotation on payload change or completion/terminal conflict, immediate detail cache
 * seeding, and in-memory session history recording.
 */
export function useStartImpactRunMutation() {
  const queryClient = useQueryClient();
  const { recordRun } = useImpactSessionHistory();
  const slotRef = useRef<ActiveIdempotencySlot | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);

  const mutation = useMutation<ImpactRun, ApiError, ValidatedChangeEvent>({
    retry: false,
    mutationFn: (event) => {
      const signature = eventSignature(event);
      if (!slotRef.current || slotRef.current.signature !== signature) {
        const nextSlot: ActiveIdempotencySlot = {
          signature,
          key: createIdempotencyKey("impact-run"),
        };
        slotRef.current = nextSlot;
        setActiveKey(nextSlot.key);
      }
      return startImpactRun(event, { idempotencyKey: slotRef.current.key });
    },
    onSuccess: (run) => {
      queryClient.setQueryData(queryKeys.impactRun(run.run_id), run);
      recordRun(run);
      slotRef.current = null;
      setActiveKey(null);
    },
    onError: (error) => {
      if (!isRetryableFailure(error)) {
        slotRef.current = null;
        setActiveKey(null);
      }
    },
  });

  const resetIdempotencyKey = useCallback(() => {
    slotRef.current = null;
    setActiveKey(null);
  }, []);

  return {
    ...mutation,
    activeIdempotencyKey: activeKey,
    resetIdempotencyKey,
  };
}
