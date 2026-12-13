# ADR-0005 — Interim file-based manifest and build record

| Item | Value |
|---|---|
| Status | Superseded (by PostgreSQL stores in `backend/app/db/`, design §12.1 phase 5) |
| Date | 2026-12-07 |
| Decisions | S1, S2, S7, S8 (synthetic graph data phase plan, approved 2026-12-07) |
| Deviates from | [ADR-0001](ADR-0001-revision-storage-and-baseline-manifest.md) §2 (manifests stored in PostgreSQL); [ADR-0004](ADR-0004-neo4j-graph-model.md) §3 (authoritative build record in PostgreSQL) |
| Ends | When the PostgreSQL manifest, validation and build-record stores are built (design §12.1 phase 5) |

## Context

The synthetic graph data phase builds the YAML source documents, the validator,
the Neo4j graph loader and graph validation tests before the Impact Engine rules
(O-4) and before any PostgreSQL store. This order was approved (decision S1).
ADR-0001 and ADR-0004 place manifests and authoritative build records in
PostgreSQL, which does not exist yet.

## Decision

1. **Manifests are immutable JSON files** under `data/synthetic/manifests/`,
   named `<manifest_id>.json`. A manifest file is never overwritten.
   - `manifest_id` is derived from the content: `MAN-` plus the first 16 hex
     characters of the SHA-256 of the canonical list of (document reference,
     file hash) pairs and the ruleset version. The same files and ruleset always
     give the same ID. The freeze time is recorded but is not part of the ID.
   - A manifest can be frozen only if validation reports no `ERROR`.
2. **Validation reports** are produced in memory and can be printed as JSON.
   They are not stored in a database.
3. **The `GraphBuild` node in Neo4j is the interim build record.** It is the
   only node whose properties change after creation (`state`, `checksum`,
   `completed_at`), and it is excluded from the graph checksum.
4. **Checksum scope (S7).** The checksum covers node and relationship content
   only. It excludes `build_id`, load times, the `GraphBuild` node and the
   `INCLUDES` relationships, which are build metadata.
5. **Evidence for Product and ECO nodes (S8).** These have no item locator, so
   their `evidence_ref` is the document reference (`PS-CF3018@B`,
   `ECO-1042@A`).
6. Access to manifests goes through one module (`app.source_docs.manifest`), so
   the PostgreSQL implementation can replace the file store without changing
   the loader.

## Consequences

- No transactional or audit data is created in this phase: no link reviews,
  ECO transitions, impact runs or decisions exist yet.
- The status overlay of ADR-0004 §8 cannot run. Every link uses its status at
  release, and query results say so (`status_basis: DOCUMENT`).
- When phase 5 is built, the existing JSON manifests are imported unchanged and
  this ADR is marked superseded.

## Alternatives considered

| Alternative | Why not chosen |
|---|---|
| Build the PostgreSQL stores first | Adds schema and container work before any graph exists; Docker is not yet usable in the development environment |
| No manifest at all (load whatever files exist) | Breaks ADR-0001's reproducibility guarantee |
