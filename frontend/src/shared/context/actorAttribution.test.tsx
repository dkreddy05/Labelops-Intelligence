import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useCallback, useMemo, useState, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  ActorContext,
  useActorAttribution,
  type ActorAttribution,
  type ActorContextValue,
} from "./actorAttribution";

function LocalMemoryActorWrapper({ children }: { children: ReactNode }) {
  const [attribution, setAttributionState] = useState<ActorAttribution | null>(null);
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

function AttributionProbe() {
  const { attribution, setAttribution, isAuthenticated, attributionMode } = useActorAttribution();
  return (
    <div>
      <span data-testid="probe-actor">
        {attribution ? `${attribution.actorId}:${attribution.actorRole}` : "none"}
      </span>
      <span data-testid="probe-auth">{String(isAuthenticated)}</span>
      <span data-testid="probe-mode">{attributionMode}</span>
      <button
        type="button"
        onClick={() => {
          setAttribution({ actorId: "USR-SYN-01", actorRole: "ENGINEERING_LEAD" });
        }}
      >
        Set probe actor
      </button>
      <button
        type="button"
        onClick={() => {
          setAttribution(null);
        }}
      >
        Clear probe actor
      </button>
    </div>
  );
}

describe("shared actorAttribution context", () => {
  it("throws when consumed outside an ActorContext provider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    try {
      expect(() => render(<AttributionProbe />)).toThrow(
        "useActorAttribution must be used within ActorProvider",
      );
    } finally {
      spy.mockRestore();
    }
  });

  it("updates attribution strictly in memory while keeping isAuthenticated=false", async () => {
    const storageSetSpy = vi.spyOn(Storage.prototype, "setItem");
    const user = userEvent.setup();
    try {
      render(
        <LocalMemoryActorWrapper>
          <AttributionProbe />
        </LocalMemoryActorWrapper>,
      );

      expect(screen.getByTestId("probe-actor")).toHaveTextContent("none");
      expect(screen.getByTestId("probe-auth")).toHaveTextContent("false");
      expect(screen.getByTestId("probe-mode")).toHaveTextContent(
        "prototype-client-supplied-audit-attribution",
      );

      await user.click(screen.getByRole("button", { name: "Set probe actor" }));
      expect(screen.getByTestId("probe-actor")).toHaveTextContent(
        "USR-SYN-01:ENGINEERING_LEAD",
      );
      expect(screen.getByTestId("probe-auth")).toHaveTextContent("false");

      await user.click(screen.getByRole("button", { name: "Clear probe actor" }));
      expect(screen.getByTestId("probe-actor")).toHaveTextContent("none");
      expect(storageSetSpy).not.toHaveBeenCalled();
    } finally {
      storageSetSpy.mockRestore();
    }
  });
});
