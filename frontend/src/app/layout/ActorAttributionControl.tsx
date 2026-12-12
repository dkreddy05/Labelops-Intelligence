import { Pencil, UserCheck } from "lucide-react";
import { useRef, useState, type KeyboardEvent, type SyntheticEvent } from "react";
import { useActorAttribution } from "@/shared/context/actorAttribution";

/**
 * Minimal in-memory editor for client-supplied prototype audit attribution.
 * Not authentication: does not verify identity or persist across reloads.
 */
export function ActorAttributionControl() {
  const { attribution, setAttribution } = useActorAttribution();
  const [isOpen, setIsOpen] = useState(false);
  const [draftActorId, setDraftActorId] = useState("");
  const [draftActorRole, setDraftActorRole] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const toggleBtnRef = useRef<HTMLButtonElement | null>(null);

  const openEditor = () => {
    setDraftActorId(attribution?.actorId ?? "");
    setDraftActorRole(attribution?.actorRole ?? "");
    setErrorMsg(null);
    setIsOpen(true);
  };

  const closeEditor = () => {
    setErrorMsg(null);
    setIsOpen(false);
    toggleBtnRef.current?.focus();
  };

  const handleSubmit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedId = draftActorId.trim();
    const trimmedRole = draftActorRole.trim();
    if (!trimmedId || !trimmedRole) {
      setErrorMsg("Actor ID and Actor Role are required.");
      return;
    }
    setAttribution({ actorId: trimmedId, actorRole: trimmedRole });
    setErrorMsg(null);
    setIsOpen(false);
    toggleBtnRef.current?.focus();
  };

  const handleClear = () => {
    setAttribution(null);
    setErrorMsg(null);
    setIsOpen(false);
    toggleBtnRef.current?.focus();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      closeEditor();
    }
  };

  const editorId = "actor-attribution-editor";
  const errorId = "actor-attribution-error";

  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <div
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs text-slate-800"
          title="Client-supplied attribution only — not cryptographically authenticated"
        >
          <UserCheck className="h-3.5 w-3.5 text-slate-600" aria-hidden="true" />
          <span className="font-mono font-medium">
            {attribution ? `${attribution.actorId} (${attribution.actorRole})` : "No actor attributed"}
          </span>
          <span className="rounded border border-slate-400 bg-white px-1 py-0.5 font-sans text-[10px] font-semibold uppercase tracking-wide text-slate-700">
            Unauthenticated
          </span>
        </div>

        <button
          ref={toggleBtnRef}
          type="button"
          onClick={() => {
            if (isOpen) {
              closeEditor();
            } else {
              openEditor();
            }
          }}
          aria-expanded={isOpen}
          aria-controls={editorId}
          aria-label="Change attribution"
          className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700"
        >
          <Pencil className="h-3 w-3" aria-hidden="true" />
          <span>{isOpen ? "Close" : "Change"}</span>
        </button>
      </div>

      {isOpen && (
        <section
          id={editorId}
          aria-label="Prototype Actor Attribution Editor"
          onKeyDown={handleKeyDown}
          className="w-full max-w-md rounded-md border border-slate-300 bg-slate-50 p-3 text-xs text-slate-800 shadow-xs"
        >
          <p className="mb-2 text-[11px] leading-snug text-slate-600">
            Prototype audit attribution only (unauthenticated, kept in memory). Values are checked
            against <code className="font-mono">REF-LABELOPS</code> by the backend without login.
          </p>

          <form onSubmit={handleSubmit} noValidate className="space-y-2.5">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <div>
                <label htmlFor="actor-id-input" className="mb-1 block font-semibold text-slate-900">
                  Actor ID
                </label>
                <input
                  id="actor-id-input"
                  type="text"
                  value={draftActorId}
                  onChange={(e) => {
                    setDraftActorId(e.target.value);
                  }}
                  placeholder="e.g. USR-SYN-03"
                  aria-invalid={errorMsg !== null}
                  aria-describedby={errorMsg ? errorId : undefined}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-xs text-slate-900 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-700"
                />
              </div>

              <div>
                <label htmlFor="actor-role-input" className="mb-1 block font-semibold text-slate-900">
                  Actor Role
                </label>
                <input
                  id="actor-role-input"
                  type="text"
                  value={draftActorRole}
                  onChange={(e) => {
                    setDraftActorRole(e.target.value);
                  }}
                  placeholder="e.g. LABELING_LEAD"
                  aria-invalid={errorMsg !== null}
                  aria-describedby={errorMsg ? errorId : undefined}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-xs text-slate-900 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-700"
                />
              </div>
            </div>

            {errorMsg && (
              <p id={errorId} role="alert" className="font-medium text-rose-800">
                {errorMsg}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                onClick={handleClear}
                className="rounded border border-slate-300 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700"
              >
                Clear attribution
              </button>
              <button
                type="button"
                onClick={closeEditor}
                className="rounded border border-slate-300 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded border border-sky-800 bg-sky-800 px-2.5 py-1 font-semibold text-white hover:bg-sky-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700"
              >
                Apply attribution
              </button>
            </div>
          </form>
        </section>
      )}
    </div>
  );
}
