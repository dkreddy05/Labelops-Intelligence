# ADR-0001 — Revision storage and document-set manifest

| Item | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-07 |
| Decisions | D6, D8 (`docs/source-docs/README.md` §11) |
| Resolves | CR-01, CR-02, MA-01, MA-02, MA-12 in [the consistency report](../architecture/01-source-document-consistency-report.md) |

## Context

`CLAUDE.md` requires an immutable record of each impact run, including the
graph and ruleset versions used. The original source-document design:

- stored one file per document, which overwrote superseded revisions;
- required every evidence reference to point to a `RELEASED` revision. Releasing
  `PS-CF3018@C` would therefore invalidate the whole downstream document set,
  and historical runs could not be re-validated;
- did not define which document revisions a run used, or what "graph version"
  and "ruleset version" mean.

## Decision

1. **One file per document revision**, named `<doc_id>@<revision>.yaml`
   (e.g. `PS-CF3018@B.yaml`). A file with `status: RELEASED` is never edited.
   Git history is a secondary audit trail, not the revision store. The proposed
   folder is `data/source-docs/` (open item O-1).
2. **Document-set manifest.** Validation, graph loading and impact runs always
   work on a frozen manifest. A manifest records:
   - one revision per document (PS, ECO, LCS, RTM, LCM, REF);
   - the SHA-256 hash of each revision file;
   - each revision's status at freeze time;
   - the ruleset version (`SRC-RULES <semver>`);
   - the freeze timestamp and the human or system that froze it.

   Manifests are immutable and stored in PostgreSQL (transactional and audit data).
3. **Validation is relative to the manifest.** Rule V-04 requires every revision
   to have been `RELEASED` at freeze time. An old manifest is re-validated against
   the statuses recorded in it, so superseded revisions stay valid for history.
4. **The ECO is frozen before assessment.** An ECO revision must be `RELEASED`
   (request content frozen) to enter a manifest. This replaces the earlier
   exception that allowed a `DRAFT` ECO. `RELEASED` for an ECO means "request
   frozen", never "change approved" (ADR-0002).
5. **Revision alignment and cascade.** Rule V-16 requires all documents in a
   manifest to reference the same PS, LCS, RTM and REF revisions. After a new
   PS revision is released, no new manifest can be frozen until LCS, RTM and LCM
   have been re-released against it. The impact report for the implementing ECO
   lists those documents.
6. **Versions.**
   - **Ruleset version:** semantic version of the validation rules in the source
     documents, starting at `SRC-RULES 1.0.0`. Any rule change bumps it.
   - **Graph version:** the manifest ID plus the graph-loader version. A graph is
     only ever built from one frozen manifest.

## Consequences

- An impact run is reproducible from its manifest: the same manifest, ruleset and
  loader produce the same graph and the same findings.
- Released files can be hash-checked at any time.
- Revising the PS forces an explicit re-release of downstream documents, which
  is intended: their links must be re-confirmed against the new values.
- More files exist (one per revision). This is acceptable at demo scale.

## Alternatives considered

| Alternative | Why not chosen |
|---|---|
| One file per document, with git history as the revision store | Resolving `PS-CF3018@A` would need git operations at run time, and hashes would depend on the git state |
| Keep the `RELEASED`-only rule and re-release everything on every change | Breaks historical re-validation |
| Allow a `DRAFT` ECO in a manifest | The content could change under the same reference (CR-01) |
