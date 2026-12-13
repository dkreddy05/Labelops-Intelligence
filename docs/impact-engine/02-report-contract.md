# 02 — Impact Report Contract & Module Views (`MA-17`)

> **SYNTHETIC — NOT REAL DATA.**

Resolves `MA-17` and defines the immutable `ImpactRun` schema and per-module read contracts (`03-knowledge-graph-design.md` §10, §12).

---

## 1. Mandatory Invariants on Every Report Response

Every `ImpactRun` record and every derived module view MUST include:

1. **`disclaimer` (Decision `D12`, `docs/source-docs/README.md` §9 verbatim):**
   > Impact findings are traceability results computed from synthetic source documents. They are not regulatory determinations, compliance findings or evidence of non-compliance. `MUST_CHANGE` means the documented links indicate that content changes **if** the proposed change is approved. Only authorized humans approve changes and release labels. Requirements marked `SYNTHETIC_PLACEHOLDER` are not real regulatory requirements.
2. **`synthetic: true`** and `synthetic_notice: "SYNTHETIC — NOT REAL DATA"` when operating on synthetic data.
3. **`source_status`** (`SYNTHETIC_PLACEHOLDER` or `CONFIRMED`) alongside every `Requirement` reference (`04-regulatory-traceability-matrix.md` §2.3).
4. **Immutability:** Reports are read strictly from PostgreSQL `impact_runs` records (`ADR-0001`, `ADR-0002`), never recomputed from a live Neo4j graph.

---

## 2. `ImpactRun` Canonical Schema

| Field | Type | Description |
|---|---|---|
| `run_id` | string (`RUN-<uuid/ulid>`) | Immutable primary key |
| `created_at` | ISO 8601 UTC timestamp | Creation time |
| `manifest_id` | string (`MAN-...`) | Frozen manifest |
| `eco_ref` | string (`ECO-1042@A`) | Evaluated ECO revision |
| `eco_content_hash` | 64-char hex SHA-256 | Hash of ECO file at run time |
| `build_id` | string | Neo4j build ID (`<manifest_id>/<loader_version>`) |
| `graph_checksum` | string (`sha256:...`) | Verified graph content checksum |
| `src_rules_version` | string | e.g. `SRC-RULES 1.0.0` |
| `impact_rules_version` | string | e.g. `IMPACT-RULES 1.0.0` |
| `status_high_water_mark` | integer | Max `link_reviews.review_id` in snapshot (`0` if none) |
| `status_basis` | list[`StatusBasisEntry`] | Per-link `{evidence_ref, document_status, effective_status, basis, review_id}` |
| `change_lines` | list[`ChangeLineSummary`] | `{change_line, parameter, old_value, new_value, resolved_variant_keys, evidence_ref}` |
| `findings` | list[`ImpactFinding`] | Ordered `MUST_CHANGE`, `REVIEW_REQUIRED`, `UNMAPPED_GAP` findings |
| `excluded_links` | list[`ExcludedLink`] | `REJECTED` `DERIVED_FROM` links with rationale & `status_basis` |
| `declared_vs_computed` | object | `{declared_elements, computed_elements, matched, declared_only, computed_additional}` |
| `validation_summary` | object | `{freeze_gaps, runtime_gaps, in_scope_gaps, out_of_scope_gaps, info_notes}` |
| `scope_keys` | list[string] | Sorted union of traversed node keys |
| `synthetic` | boolean | `true` for synthetic corpus |
| `disclaimer` | string | Exact `D12` disclaimer text |

### `ImpactFinding` Item Shape

| Field | Type | Notes |
|---|---|---|
| `finding_id` | string | Deterministic ID within run, e.g. `FND-001` or `<classification>:<subject_key>` |
| `classification` | enum | `MUST_CHANGE`, `REVIEW_REQUIRED`, `UNMAPPED_GAP` |
| `subject_key` | string | e.g. `CF3018:LE-010` or `GAP:V-13:LCM-CF3018@A#CFG-008` |
| `subject_label` | string | Human-readable element name or gap description |
| `link_key` | string \| null | e.g. `CF3018:LE-010/DF-01` (`null` for `UNMAPPED_GAP`) |
| `evidence_ref` | string | e.g. `LCS-CF3018@B#LE-010/DF-01` or gap subject ref |
| `derivation_type` | string \| null | `CONDITIONAL`, `DIRECT_VALUE`, `INDIRECT` |
| `effective_status` | string \| null | `VERIFIED`, `UNVERIFIED` |
| `status_basis` | string \| null | `DOCUMENT` or `REVIEW` |
| `proposed_content` | string \| null | Defined target symbol/text from `value_map` if present |
| `label_revisions` | list[string] | Affected `CURRENT` revisions of `ACTIVE` labels |
| `artwork_refs` | list[object] | `{revision, artwork_id, artwork_revision}` |
| `configurations` | list[string] | Affected `ACTIVE` configuration keys |
| `markets` | list[string] | Affected `REF:MKT-...` keys |
| `languages` | list[string] | Affected `REF:LANG-...` keys |
| `packaging` | list[string] | Affected `REF:PKG-...` keys |
| `trace_rows` | list[object] | `{row, requirement, market, status_at_release, effective_status, source_status, source, evidence_ref}` |
| `trace_warnings` | list[string] | e.g. `UNVERIFIED_TRACE_ROW`, `UNCONFIGURED_APPLICABLE_MARKET` |
| `evidence_path` | list[str] | Ordered human-readable chain (ECO → ChangeLine → Parameter → Element → Revision → Configuration / Requirement) |

---

## 3. Downstream Module Views (`MA-17`)

Each view is a **read-only projection** of a persisted `ImpactRun` (plus current `finding_decisions` / `link_reviews` for Workflow/Compliance status display). No view writes decisions via the engine.

| Module | Endpoint Concept | Projected Fields & Purpose |
|---|---|---|
| **Authoring** | `GET /impact-runs/{run_id}/views/authoring` | Affected `label_revisions`, `elements`, `proposed_content`, `derivation_type`, and `MUST_CHANGE` vs `REVIEW_REQUIRED` flags. Engine reports targets only; Authoring owns wording/rendering. |
| **Compliance** | `GET /impact-runs/{run_id}/views/compliance` | `REVIEW_REQUIRED` findings (`UNVERIFIED` / `INDIRECT` links), `UNMAPPED_GAP` findings, `excluded_links`, `trace_rows` with `source_status` and `trace_warnings`, and `status_basis` for link-review prioritization. |
| **Translation** | `GET /impact-runs/{run_id}/views/translation` | Non-English `(configuration, label_revision, language)` pairs where affected elements are `translatable` or flagged by `LCM-08` `INFO` notes, plus `UNMAPPED_GAP` language gaps (`CFG-008` / `LANG-fr`). |
| **Artwork Verification** | `GET /impact-runs/{run_id}/views/artwork` | Affected `label_revisions` with `(artwork_id, artwork_revision)`, `packaging`, symbol targets (`USES_SYMBOL` / `proposed_content`), and `MUST_CHANGE` element list. |
| **Workflow** | `GET /impact-runs/{run_id}/views/workflow` | Run readiness summary for `W-02`: `run_id`, `eco_ref`, `eco_content_hash`, total findings count, count of findings with human `finding_decisions`, unresolved `UNMAPPED_GAP` / `REVIEW_REQUIRED` counts, and `declared_vs_computed` diff. |
