# ADR-0004 — Neo4j graph model

| Item | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-07 |
| Decisions | G1–G13 ([knowledge graph design](../architecture/03-knowledge-graph-design.md) §13) |
| Extends | [ADR-0001](ADR-0001-revision-storage-and-baseline-manifest.md) §6, [ADR-0002](ADR-0002-human-decisions-and-eco-lifecycle.md) §3, [ADR-0003](ADR-0003-identity-and-relationship-naming.md) §1 and §5 |

## Context

ADR-0003 fixed entity identity and relationship names, but stated that it is
not the Neo4j schema. The approved
[knowledge graph design](../architecture/03-knowledge-graph-design.md)
proposes several items that go beyond ADR-0001 to ADR-0003 (marked [ADR-EXT]
there). This ADR records them so that they are binding. Details such as the
property lists, the constraint table and the validation checks stay in the
design document.

## Decision

1. **Graph versioning (G1).** One Neo4j database holds builds that are kept
   apart by a `build_id` property:
   - A **build** is the graph loaded from one frozen manifest by one loader
     version. `build_id` is the graph version of ADR-0001 §6.
   - Every node and relationship carries `build_id`. Uniqueness is (`build_id`,
     `key`) for nodes and (`build_id`, `link_uid`) for relationships.
   - A completed build is never modified.
   - Rebuilding from the manifest's files is the recovery and audit path.
   - Every graph query must filter on one `build_id`. A repository layer
     enforces this.
2. **Edition (G2).** Neo4j Community, with a pinned 5.x version.
   - Existence constraints are enforced by the loader (Pydantic) and a
     post-load audit query.
   - Before any constraint is created, confirm that the pinned version supports
     composite uniqueness and relationship uniqueness.
3. **Build metadata (G11).** Two node types are added to ADR-0003 §5:
   - `GraphBuild`: one per build. It holds the manifest, loader version, ruleset
     version, checksum and state (`LOADING`, `COMPLETE`, `FAILED`).
   - `DocumentRevision`: one per manifest member, linked by `GraphBuild
     -[:INCLUDES]-> DocumentRevision`.

   The authoritative build record is in PostgreSQL. Queries run only against
   `COMPLETE` builds.
4. **Graph checksum.** Each build has a deterministic checksum: a hash of the
   canonically sorted nodes and relationships. Every impact run records it and
   checks it before running.
5. **Keys (G3, G4).** These extend ADR-0003 §1:
   - Product: `CF3018` (the product token itself).
   - ECO and ChangeLine are global: `ECO-1042`, `ECO-1042/CHG-01`.
   - `DocumentRevision` uses the document reference as its key
     (`PS-CF3018@B`). This is the only allowed use of `@` in a key, because the
     key is a reference, not an ID.
   - The relationship identity property is named `link_uid`
     (`<evidence_ref>|<TYPE>|<target key>`), so that it is not confused with
     the LCS `link_id` (`DF-NN`).
6. **Market language scope (G5).** Add `TRACES_LANGUAGE` (Market → Language,
   with property `product`) for the RTM `market_language_scope`.
   - `declared_impacts` and `non_label_parameters` are **not** graph
     relationships. They are read from the manifest's parsed documents.
   - No `Gap`, `AFFECTS` or `IMPACTS` types exist. Computed impact lives only
     in impact runs (PostgreSQL).
7. **Status at release only.** Judgement relationships (`DERIVED_FROM`,
   `SATISFIED_BY`) carry the verification block at release as flattened
   `verif_*` properties. The graph is never updated with later reviews.
8. **Query-time status overlay (G8).** This extends ADR-0002 §3:
   - At run start, the engine reads link reviews and a high-water mark (the
     highest review-record ID) in one transaction.
   - It applies the effective status in code, after a traversal that does not
     filter on status.
   - For each link, the run records the status basis: document status, review
     ID or "document", and effective status.
   - Coverage rules V-09, V-10, V-11 and V-15 are re-evaluated with the run's
     status snapshot, next to the gaps found at freeze.
9. **No carry-over of reviews (G7).** A link review applies only to the
   revisioned evidence reference it names (e.g. `LCS-CF3018@B#LE-014/DF-02`).
   A review reaches a later revision only through a re-release (ADR-0002,
   Consequences).
10. **Gaps.** Gaps stay in PostgreSQL as validation output. The engine
    intersects them with the keys that are in scope for the traversal.
11. **Rule versions (G10).** The classification rules (O-4) have their own
    version, separate from `SRC-RULES`. Both are recorded in every impact run.
12. **Encoding (G12).** Maps are stored as JSON-string properties with a
    `_json` suffix. `external_refs` is a string list of `system|id` values.
13. **Write separation.** Only the graph loader writes to Neo4j. The engine,
    report APIs and AI components use read-only sessions. Reports are served
    from PostgreSQL run records only.
14. **Retention (G9).** Builds referenced by open ECOs are kept. Other builds
    may be deleted after N days; the value of N is still to be set. They can
    always be rebuilt.

## Consequences

- Several manifests (for example two ECOs against the same baseline) can coexist
  in one Community database without leaking into each other.
- The same manifest and loader version give the same graph and checksum, which
  completes the reproducibility guarantee of ADR-0001.
- Every query must carry `build_id`. Missing it is a defect, caught by test
  G-12 in the design.
- Link reviews made after freeze can open or close coverage gaps in a run
  without any document change. The run record shows this.
- Three source-document items still have no evidence locator (G6). Adding
  them requires a later revision of the source-document specs.

## Alternatives considered

| Alternative | Why not chosen |
|---|---|
| One database per manifest | Needs Enterprise multi-database. The same loader could target it later |
| One cumulative graph with `valid_from`/`valid_to` | Manifests are sets, not a timeline; loads would modify existing nodes |
| Write review outcomes into the graph | Modifies completed builds and copies audit data into the graph (ADR-0002) |
| `Gap` nodes with `ABOUT` edges | A gap has no source evidence; gaps are rule output |
| Product-scoped ECO keys (`CF3018:ECO-1042`) | ECO is a global document ID in README §4.3 |
