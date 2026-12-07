# ADR-0002 — Human decisions and the ECO lifecycle are audit records

| Item | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-07 |
| Decisions | D7, D9 (`docs/source-docs/README.md` §11) |
| Resolves | CR-03, MA-03 in [the consistency report](../architecture/01-source-document-consistency-report.md) |

## Context

The original design stored mutable state inside document revisions that are
meant to be immutable:

- the ECO's `eco_state` and `state_history`;
- link verification statuses, including an AI-suggested `UNVERIFIED` link
  inside the released `LCS-CF3018@B`.

Every later human decision would have required either a silent edit or a new
document revision. A new revision would cascade under ADR-0001. The design also
mixed up approval of the ECO *document* with approval of the *change*, and did
not require an impact assessment before approval. `CLAUDE.md` requires that
graph data and transactional/audit data are kept separate, and that humans
authorize.

## Decision

1. **Released documents never change.** They record facts and links as
   released, including each judgement-based link's status at release.
2. **Human decisions made after release are append-only audit records in
   PostgreSQL.** The following are conceptual record types, not a schema:

   | Record | Content | Owner |
   |---|---|---|
   | ECO state transition | ECO reference, from/to state, role, user ID, timestamp, comment | Workflow |
   | CCB decision | ECO revision, decision (approve/reject), members, timestamp, linked impact run | Workflow |
   | Link review | Link evidence reference (e.g. `LCS-CF3018@B#LE-014/DF-02`), new status, role, user ID, timestamp, rationale | Compliance / Labeling |
   | Finding decision | Impact run, finding, decision, role, user ID, timestamp, rationale | Workflow |
   | Impact run | Manifest, ECO reference and hash, ruleset and graph versions, findings, excluded links, validation output, timestamp | Impact Engine (write once) |

   Records are never updated or deleted. A correction is a new record.
3. **Effective link status** is the latest link-review record for that link,
   or the status in the document if there is none. Each impact run records
   which status it used and where it came from.
4. **Document release is not link verification.** Approving an LCS or RTM
   revision releases the document. It does not verify the judgement-based links
   inside it.
5. **ECO lifecycle:** `PROPOSED → UNDER_IMPACT_ASSESSMENT → APPROVED | REJECTED
   → IMPLEMENTED`, plus `CANCELLED`. The state is held only in these records.
   The ECO document's header `status` describes the request document only.
6. **Approval gate (D9).** Workflow refuses `APPROVED` unless:
   - a CCB decision record exists;
   - a completed impact run exists for the current ECO revision;
   - every finding of that run has a human finding decision.

   A new ECO revision invalidates earlier runs for approval.
7. **AI and the engine never write decisions.** They may create suggestions
   (always `UNVERIFIED`) and impact runs. Only human REF users may create
   transitions, CCB decisions, link reviews and finding decisions.

## Consequences

- Documents stay immutable and hash-stable (ADR-0001).
- The audit trail answers who decided what, when and why, without editing history.
- An impact run must state which link statuses it used, because those can change
  between runs without any document changing.
- The Workflow and Compliance modules must expose these records to the engine
  read-only.
- A later decision to promote reviewed links into a new document revision
  (for example the next LCS release) is a normal re-release under ADR-0001.

## Alternatives considered

| Alternative | Why not chosen |
|---|---|
| Keep decisions in the YAML documents (new revision per decision) | Every review triggers a revision cascade; workflow state ends up in the graph source |
| Mutable status columns instead of append-only records | Loses history; conflicts with "immutable record" |
