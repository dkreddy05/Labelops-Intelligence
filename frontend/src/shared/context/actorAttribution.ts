import { createContext, useContext } from "react";

export interface ActorAttribution {
  actorId: string;
  actorRole: string;
}

export interface ActorContextValue {
  attribution: ActorAttribution | null;
  setAttribution: (next: ActorAttribution | null) => void;
  /**
   * Explicitly false: backend governance checks validate client-supplied actor fields
   * against REF-LABELOPS without JWT, OIDC, or mTLS cryptographic authentication.
   */
  readonly isAuthenticated: false;
  readonly attributionMode: "prototype-client-supplied-audit-attribution";
}

export const ActorContext = createContext<ActorContextValue | null>(null);

export function useActorAttribution(): ActorContextValue {
  const ctx = useContext(ActorContext);
  if (!ctx) {
    throw new Error("useActorAttribution must be used within ActorProvider");
  }
  return ctx;
}
