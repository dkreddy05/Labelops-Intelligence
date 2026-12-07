# 02 — Consistency Report Resolution

This document tracks how each finding in
[01-source-document-consistency-report](01-source-document-consistency-report.md)
was resolved. The report itself is kept unchanged as a record of the state at
commit `70081dc`.

| Item | Value |
|---|---|
| Date | 2026-12-07 |
| Decisions applied | D1–D13, approved 2026-12-07 (`docs/source-docs/README.md` §11) |
| ADRs | [ADR-0001](../decisions/ADR-0001-revision-storage-and-baseline-manifest.md), [ADR-0002](../decisions/ADR-0002-human-decisions-and-eco-lifecycle.md), [ADR-0003](../decisions/ADR-0003-identity-and-relationship-naming.md) |

Abbreviations:

- **Status:** **Resolved**; **Partly**, with the remainder tracked as an open item;
  **Deferred**, to a later phase.
- **Document codes:** `README` = `docs/source-docs/README.md`; `01`–`06` = the
  source documents.

## Summary

| Severity | Total | Resolved | Partly | Deferred |
|---|---|---|---|---|
| Critical | 4 | 4 | 0 | 0 |
| Major | 17 | 15 | 1 | 1 |
| Minor | 16 | 15 | 1 | 0 |

## Critical

| ID | Status | Resolution | Where |
|---|---|---|---|
| CR-01 | Resolved | Frozen manifest with content hashes, statuses at freeze, ruleset version; the ECO must be `RELEASED` and its hash travels with the event; graph version = manifest + loader version | ADR-0001; README §7.1; 02 §3 |
| CR-02 | Resolved | V-04 is checked against the statuses recorded in the manifest; V-16 alignment rule and revision-cascade policy | ADR-0001; README §7.3 |
| CR-03 | Resolved | ECO lifecycle, CCB decisions and link reviews are append-only PostgreSQL records; effective-status rule; document release ≠ link verification | ADR-0002; README §5.2; 02 §1–2 |
| CR-04 | Resolved | Separate `labels`, `label_revisions` (with history) and `configurations`; artwork split into `artwork_id` + `artwork_revision` | 05 §1–5; ADR-0003 |

## Major

| ID | Status | Resolution | Where |
|---|---|---|---|
| MA-01 | Resolved (differently) | Instead of allowing `IN_REVIEW`, the ECO must be `RELEASED` (frozen) to enter a manifest. This removes the exception entirely and also closes CR-01 | ADR-0001 §4; README V-04; 02 §3, §8 |
| MA-02 | Resolved | One file per revision, `<doc_id>@<revision>.yaml` | ADR-0001; README §6 |
| MA-03 | Resolved | `MODIFIES` → `PROPOSES_CHANGE_TO`; ECO header approvals cover the request document only; CCB decisions recorded separately; approval gate W-02 | ADR-0002; ADR-0003; 02 §1–2 |
| MA-04 | Resolved | Per-variant `values[]`; ECO `variant_scope: ALL_ACTIVE \| LISTED`, expanded at load and recorded in the run | 01 §2.4; 02 §4.3 |
| MA-05 | Resolved | `DF-NN` link IDs; link identity = (evidence reference, type, target) | README §3; 03 §2.2 |
| MA-06 | Resolved | `SATISFIED_BY` carries `market`; `APPLIES_IN` evidence is the requirement entry | README §3; 04 §3 |
| MA-07 | Resolved | `HAS_VARIANT` added; `HAS_PARAMETER` (Variant → Parameter) replaces `BELONGS_TO` | README §3; 01 §3 |
| MA-08 | Resolved | New REF document (markets, languages, packaging, symbols, placeholder sources, roles, users); `label_type` replaced by `document_kind` plus configuration `packaging` | 06; 05 §2 |
| MA-09 | Resolved | One configuration per explicit (variant, market, language, packaging) | 05 §2.4, §5 |
| MA-10 | Resolved | Regex for every ID kind, including `ROW-`, `ART-SYN-`, `SYM-SYN-`, `SRC-SYN-`, `USR-SYN-`, `APR-SYN-`; design records via `external_refs` | README §4.3 |
| MA-11 | Resolved | Product-scoped global keys; `external_refs`; identity independent of revision | README §4.1–4.2; ADR-0003 |
| MA-12 | Resolved | V-16 revision alignment | README §7.3 |
| MA-13 | Resolved | `approval_id` and `approver_id`; `reviewer_id`; required `origin`; `suggested_by`/`suggested_on`; `supersedes` as a document reference; `change_history.eco_ref`; content hash in the manifest | README §5.2, §6; ADR-0001 |
| MA-14 | Resolved | Single coverage definition (D11); V-09, V-10, V-11 and V-15 restated | README §5.4, §7.3 |
| MA-15 | Partly | Resolved now: D10 rule for verified `INDIRECT` links; gap-ID format; provisional rules stated in 05 §6. Open: full classification rules, including market scope when `APPLIES_IN` and `FOR_MARKET` disagree, and unverified trace rows | README §5.2; 05 §6; open item O-4 |
| MA-16 | Resolved | Mandatory disclaimer; "validated ≠ approved" in the event contract; RTM states that verifying a row confirms the mapping only; `UNMAPPED_GAP` described as a traceability gap | README §9; 02 §3; 04 §1; 05 §6.3 |
| MA-17 | Deferred | Report contract and per-module views belong to the Impact Engine specification phase. Already fixed: the engine reports targets and Authoring renders content | O-4; 05 §6.3 |

## Minor

| ID | Status | Resolution | Where |
|---|---|---|---|
| MI-01 | Resolved | Product token rule and regex | README §4.1, §4.3 |
| MI-02 | Resolved | Document-reference and item-reference forms defined; faulty example removed | README §5.1 |
| MI-03 | Resolved | Example uses `REQ-SYN-001` | README §4.3 |
| MI-04 | Resolved | Rule for bare IDs vs references | README §5.1 |
| MI-05 | Resolved | Shared status vocabularies; `ACTIVE`/`CURRENT` qualifiers stated in every coverage rule | README §6, §7.3 |
| MI-06 | Resolved | `INFO` severity added; the old ECO-11 moved into the event contract | README §7.2; 02 §3 |
| MI-07 | Resolved | Controlled role and user vocabulary; every document uses role codes | 06; all headers |
| MI-08 | Resolved | `LE-014` described as on cartons and IFUs; `REQ-SYN-004` is "potential scope" | 01 §5; 03 §5; 04 §6 |
| MI-09 | Resolved | Oracle uses full IDs throughout | 05 §6 |
| MI-10 | Resolved | `declared_impacts[].element_ref` required | 02 §4.4 |
| MI-11 | Resolved | Text `value_map` for `CONDITIONAL` text; `LE-011` has defined text per value | 03 §2.2, §5 |
| MI-12 | Resolved | `LE-013` states that the manufacture date comes from the lot record, outside the source documents | 03 §5 |
| MI-13 | Resolved | `eco_number` and `eco.title` removed; RTM-05 uniqueness rule. `product.product_ref` deliberately kept, with PS-01 | 02 §4.1; 04 §4; 01 §2.1 |
| MI-14 | Resolved | `requirement_version`, `source_ref`, `effective_date`; `assumed_source` only for placeholders | 04 §2.3 |
| MI-15 | Resolved | IDs kept, with regex; the label ID's middle token declared a mnemonic only | README §4.3 |
| MI-16 | Partly | Structured `effectivity` done; REF records carry `synthetic: true`. Open: a general record-level synthetic flag | 02 §4.5; 06; open item O-3 |

## Re-check of the ECO-1042 oracle

The expected impact in `05 §6` was rebuilt with full IDs against the revised
documents. The outcome is unchanged in substance:

| Finding | Subject |
|---|---|
| `MUST_CHANGE` | `LE-010`, `LE-011` |
| `REVIEW_REQUIRED` | `LE-014` |
| `UNMAPPED_GAP` | (`MKT-EU`, `LANG-fr`) |
| Excluded link | `LE-015/DF-02` |

It is now expressed in terms of label revisions and configurations.
`CFG-008` replaces `LBL-IFU-002` as the gap subject.
