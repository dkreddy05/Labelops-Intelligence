# 01 — Impact Engine Classification Rules (`IMPACT-RULES 1.0.0`)

> **SYNTHETIC — NOT REAL DATA.** Examples reference the synthetic CF-3018 /
> ECO-1042 corpus.

Resolves `MA-15` and specifies `O-4` classification semantics (`03-knowledge-graph-design.md` §8–§9, `05-label-configuration-matrix.md` §6).

---

## 1. Preconditions (Hard Gates)

Before classifying any candidate, the engine MUST enforce:

1. **Change-event validity (`02-engineering-change-order.md` §3):**
   - `manifest_id` exists in PostgreSQL and was frozen with **0 `ERROR`** findings under `SRC-RULES`.
   - `eco_ref` is in that manifest, has `status_at_freeze == "RELEASED"`, and its SHA-256 equals `eco_content_hash`.
   - ECO Workflow state in PostgreSQL is `UNDER_IMPACT_ASSESSMENT`.
2. **Graph build integrity (`ADR-0004` §1, §4):**
   - A `COMPLETE` build exists in PostgreSQL (`graph_builds`) and Neo4j (`GraphBuild`) for `manifest_id`.
   - The stored build `checksum` matches the verified graph checksum.

If any precondition fails, the run MUST abort without writing an `ImpactRun` (or record a `FAILED` attempt audit event without findings).

---

## 2. Effective-Status Overlay & High-Water Mark (`G8`, `ADR-0002`)

In a single PostgreSQL `REPEATABLE READ` transaction at run start:

1. Read `high_water_mark` = `COALESCE(MAX(review_id), 0)` from `link_reviews`.
2. For every judgement-based `evidence_ref` in the manifest (`DERIVED_FROM` and `SATISFIED_BY` links):
   - If one or more `link_reviews` exist for that exact revisioned `evidence_ref` (`G7`: no cross-revision carry-over) with `review_id <= high_water_mark`, `effective_status` = latest review's `new_status` (`status_basis = "REVIEW"`, recording `review_id`).
   - Otherwise, `effective_status` = `verif_status_at_release` (`status_basis = "DOCUMENT"`, `review_id = null`).
3. Record one `StatusBasis` entry per evaluated link in the `ImpactRun`.

---

## 3. Candidate Classification Rules (`DERIVED_FROM` Links)

For each ECO `ChangeLine` (`parameter`, `old_value`, `new_value`, `resolved_variant_keys`):

Every `(LabelElement)-[d:DERIVED_FROM]->(Parameter)` edge is evaluated using its `effective_status` and `derivation_type`:

| Rule ID | Condition | Outcome | Notes |
|---|---|---|---|
| **IE-01** | `effective_status == "REJECTED"` | **Excluded (`excluded_links`)** | **Never traversed** (`G-11`). Recorded with `evidence_ref`, `status_at_release`, `effective_status`, `status_basis`, `origin`, and `rationale`. |
| **IE-02** | `effective_status == "UNVERIFIED"` (any `derivation_type`, including `AI_SUGGESTED`) | **`REVIEW_REQUIRED`** | `UNVERIFIED` links MUST NEVER produce `MUST_CHANGE` (`G-11`). |
| **IE-03** | `effective_status == "VERIFIED"` AND `derivation_type == "INDIRECT"` | **`REVIEW_REQUIRED`** | Human judgement required to determine concrete wording/artwork impact (`D10`). |
| **IE-04** | `effective_status == "VERIFIED"` AND `derivation_type == "DIRECT_VALUE"` | **`MUST_CHANGE`** | Element displays parameter value via `{PARAM-...}` placeholder. |
| **IE-05** | `effective_status == "VERIFIED"` AND `derivation_type == "CONDITIONAL"` AND `new_value` has an entry in `value_map` | **`MUST_CHANGE`** | `proposed_content = value_map[canonical(new_value)]` (or `"OMIT"`). |
| **IE-06** | `effective_status == "VERIFIED"` AND `derivation_type == "CONDITIONAL"` AND `new_value` is **missing** from `value_map` | **`REVIEW_REQUIRED`** + emits **`GAP:IE-06:<evidence_ref>`** | Surface missing content definition explicitly; never silently drop or guess (`CLAUDE.md` no silent gaps; §12.1 Phase 9 mutation case). |

### Scope Expansion for Non-Excluded Candidates

For every non-excluded `LabelElement` (`MUST_CHANGE` or `REVIEW_REQUIRED`):

- Traverse only `ACTIVE` labels → `CURRENT` `LabelRevision` (`SUPERSEDED` revisions such as `LBL-CARTON-001/REV-B` are never traversed).
- Traverse only `ACTIVE` `LabelConfiguration` nodes referencing a `CURRENT` revision and `CONFIGURES` one of `resolved_variant_keys`.
- Collect `markets`, `languages`, `packaging` from those configurations.
- Compute `scope_keys` = union of in-scope `LabelElement`, `LabelRevision`, `LabelConfiguration`, `ProductVariant`, `Parameter`, `Market`, and `Requirement` keys touched by the traversal.

---

## 4. Regulatory Traceability & `MA-15` Edge Cases

### 4.1 Unverified vs Verified `SATISFIED_BY` Trace Rows (`MA-15`)

For each non-excluded `LabelElement`, evaluate `(Requirement)-[s:SATISFIED_BY]->(LabelElement)` edges using the same `effective_status` overlay:

- `effective_status == "REJECTED"`: excluded from `trace_rows` (recorded in `excluded_trace_rows` for auditability; does not count as coverage per `D11`).
- `effective_status == "VERIFIED"`: included normally in `trace_rows`.
- `effective_status == "UNVERIFIED"`: included in `trace_rows` with `trace_status = "UNVERIFIED"` and adds a `trace_warning` (`"UNVERIFIED_TRACE_ROW"`). **Escalation rule (`IE-07`):** if a `MUST_CHANGE` element is backed *only* by `UNVERIFIED` trace rows in an affected market, retain `MUST_CHANGE` on the element (content must change) and attach an explicit `UNVERIFIED_TRACE_ROW` review notice for Compliance (never silently treat an unverified trace row as confirmed regulatory mapping).

### 4.2 Market Scope Disagreement: `APPLIES_IN` vs Configuration `FOR_MARKET` (`MA-15`)

Compare markets from in-scope `LabelConfiguration` (`config_markets`) against `Requirement.applies_in` and `SATISFIED_BY.market` (`trace_markets`) for each requirement linked to an affected element:

1. **In-scope market missing a non-`REJECTED` trace row (`config_market ∈ applies_in`, `config_market ∉ trace_markets`):** covered by runtime `V-11` gap evaluation → surfaced as `UNMAPPED_GAP` (`GAP:V-11:...`).
2. **Market in `applies_in` with non-`REJECTED` trace row, but not in `config_markets`:** requirement applies to a market not currently configured for this affected element's configurations — recorded on the finding as `unconfigured_applicable_markets` (informational traceability flag; does not expand configurations).
3. **`config_market` not in `applies_in` for a linked requirement:** recorded as `non_applicable_config_markets` (informational; requirement does not govern that market).

---

## 5. Runtime Gap Re-Evaluation & `UNMAPPED_GAP` (`G6`, `G8`)

Because link reviews in PostgreSQL can change `effective_status` after manifest freeze:

1. Re-evaluate status-dependent coverage rules **`V-09` (if applicable), `V-10`, `V-11`, and `V-15`** using the run's `effective_status` snapshot (so a post-freeze `REJECTED` review can open a new `GAP`, and a `VERIFIED`/`UNVERIFIED` review can close one).
2. Combine with status-independent freeze gaps (`V-12`, `V-13`, `V-14`).
3. **Gap Join (`IE-08`):** For every gap `(gap_id, subject_keys)`:
   - If `set(subject_keys) & scope_keys` is non-empty (or if the gap is `IE-06` on an in-scope `DERIVED_FROM` link) → emit an **`UNMAPPED_GAP`** finding in `findings[]`.
   - Otherwise → list in `out_of_scope_gaps[]` in the `ImpactRun` validation summary (never dropped silently).

---

## 6. Declared Impacts Comparison

Compare `ECO.declared_impacts[].element_ref` (resolved to `LabelElement` keys) against computed non-excluded `MUST_CHANGE` + `REVIEW_REQUIRED` elements:

- `declared_only`: elements declared by the ECO requester but not reached by computed links.
- `computed_additional`: elements computed by traversal (`LE-011`, `LE-014` in ECO-1042) that the requester omitted (`LE-010` only in ECO-1042).
- `matched`: elements present in both.

`declared_impacts` NEVER adds or removes computed findings (`CODE decides scope`).
