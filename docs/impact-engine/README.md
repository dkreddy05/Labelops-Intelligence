# Impact Engine Specification (O-4)

> **SYNTHETIC — NOT REAL DATA.** All examples, ECO-1042 / CF-3018 values, and
> placeholder requirements referenced here are illustrative prototypes.
> Graph connectivity and impact classifications are traceability results, never
> regulatory determinations or approvals (`docs/source-docs/README.md` §9).

| Item | Value |
|---|---|
| Ruleset Version | `IMPACT-RULES 1.0.0` (G10) |
| Closes | Open item `O-4`, `MA-15` (classification rules), `MA-17` (report contract & module views) |
| Binding Inputs | `CLAUDE.md`; `docs/source-docs/` README & 01–06; `ADR-0001`–`ADR-0004`; `docs/architecture/03-knowledge-graph-design.md` |

---

## 1. Purpose and Boundaries

The Impact Engine takes a **validated change event** (`eco_ref`, `eco_content_hash`, `manifest_id`), verifies the pinned graph build and PostgreSQL review state, traverses candidate dependencies via read-only Neo4j queries, applies deterministic classification rules (`IMPACT-RULES 1.0.0`), and writes **one immutable `ImpactRun` record** to PostgreSQL.

Non-negotiable boundaries:

1. **CODE decides scope.** Deterministic graph traversal and classification rules compute scope and findings. AI never computes scope or changes classifications (`CLAUDE.md`).
2. **Read-only on Neo4j.** The Impact Engine only reads `COMPLETE` builds scoped by `$build_id` via `GraphRepository` and verifies the build's `checksum` before classifying (`ADR-0004` §1, §4).
3. **Write-once on PostgreSQL.** Every run records its inputs (`manifest_id`, `eco_ref`, `eco_content_hash`, `build_id`, `graph_checksum`, `src_rules_version`, `impact_rules_version`, `status_high_water_mark`) and is never mutated after completion (`ADR-0001`, `ADR-0002`).
4. **Humans authorize.** The Impact Engine never approves ECOs, never transitions Workflow state (`W-04`), and never writes `finding_decisions` or `link_reviews` (`ADR-0002`).
5. **Validated ≠ Approved.** Receiving a validated change event only means the frozen document set has zero `ERROR` validation findings and the ECO is `RELEASED` and `UNDER_IMPACT_ASSESSMENT`.

## 2. Files in this Specification

| File | Scope |
|---|---|
| `README.md` | Overview, boundaries, versioning (`G10`), open-item disposition |
| `01-classification-rules.md` | Deterministic rules (`MUST_CHANGE`, `REVIEW_REQUIRED`, `UNMAPPED_GAP`), effective-status overlay, `MA-15` edge cases |
| `02-report-contract.md` | Immutable `ImpactRun` schema, per-module read views (`MA-17`), mandatory `D12` disclaimer & `source_status` rules |

## 3. Open-Item Dispositions

- **O-4 / MA-15 / MA-17:** Specified in `01-classification-rules.md` and `02-report-contract.md`.
- **G9 (Build retention):** Builds referenced by any non-terminal ECO (`PROPOSED`, `UNDER_IMPACT_ASSESSMENT`, `APPROVED`) are pinned; unreferenced builds are eligible for retention cleanup after **30 days** (always rebuildable from immutable manifests).
- **O-2 / O-3 / G6:** Carried as source-document follow-ups outside the classification ruleset; `synthetic: true` and `source_status` remain mandatory on every requirement and run record.
