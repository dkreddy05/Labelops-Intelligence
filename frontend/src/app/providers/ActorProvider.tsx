import { useCallback, useMemo, useState, type ReactNode } from "react";
import {
  ActorContext,
  type ActorAttribution,
  type ActorContextValue,
} from "@/shared/context/actorAttribution";

export interface ActorProviderProps {
  children: ReactNode;
  initialAttribution?: ActorAttribution | null;
}

/**
 * Temporary audit-attribution provider only (NOT authentication or authorization).
 * State stays strictly in React memory; nothing is persisted in browser storage.
 */
export function ActorProvider({ children, initialAttribution = null }: ActorProviderProps) {
  const [attribution, setAttributionState] = useState<ActorAttribution | null>(initialAttribution);

  const setAttribution = useCallback((next: ActorAttribution | null) => {
    setAttributionState(next);
  }, []);

  const value = useMemo<ActorContextValue>(
    () => ({
      attribution,
      setAttribution,
      isAuthenticated: false,
      attributionMode: "prototype-client-supplied-audit-attribution",
    }),
    [attribution, setAttribution],
  );

  return <ActorContext.Provider value={value}>{children}</ActorContext.Provider>;
}
