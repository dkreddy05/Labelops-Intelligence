# 02 — Engineering Change Order (ECO)

> **SYNTHETIC — NOT REAL DATA.** ECO-1042 and all values below are illustrative
> prototypes. They describe no real product, manufacturer or change.

Shared conventions are defined in the [overview](README.md). This file adds
only what is specific to the Engineering Change Order.

## 1. Purpose

The ECO document is the **change request**: which parameter values someone
proposes to change, for which variants, and why. It is the input that starts an
impact assessment.

The ECO document is **not** the change decision. Two things are kept apart:

| Layer | What it holds | Where it lives | Can change? |
|---|---|---|---|
| ECO document revision | The request: baseline, change lines, rationale, declared impacts | YAML file, one per revision | No, once `RELEASED` |
| Change lifecycle | State (`PROPOSED` … `IMPLEMENTED`), CCB decisions, links to impact runs | PostgreSQL audit records, owned by Workflow (ADR-0002) | Append-only |

| Item | Value |
|---|---|
| Doc ID | `ECO-1042` |
| `doc_type` | `ECO` |
| Owner role | `MANUFACTURING_ENGINEER` (requester) |
| Release approvers (document) | `MANUFACTURING_ENGINEER`, `QUALITY` (they confirm the request is complete, **not** that the change is approved) |
| Change decision | Change Control Board (`CCB_CHAIR`, `CCB_MEMBER`), recorded in PostgreSQL |

## 2. Change lifecycle (stored in PostgreSQL, not in this document)

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> UNDER_IMPACT_ASSESSMENT
    UNDER_IMPACT_ASSESSMENT --> APPROVED
    UNDER_IMPACT_ASSESSMENT --> REJECTED
    APPROVED --> IMPLEMENTED
    PROPOSED --> CANCELLED
    UNDER_IMPACT_ASSESSMENT --> CANCELLED
```

Workflow rules (enforced by Workflow on the PostgreSQL records):

| Rule | Check |
|---|---|
| W-01 | Every transition follows the diagram and is recorded with a human role, user ID and date (REF) |
| W-02 | `UNDER_IMPACT_ASSESSMENT → APPROVED` requires: a CCB decision record, a completed impact run for the **current** ECO revision, and a recorded human decision on every finding of that run (decision D9) |
| W-03 | A new ECO revision makes earlier impact runs unusable for approval; a new run is required |
| W-04 | The Impact Engine and AI components may read the state but never write a transition |
| W-05 | `IMPLEMENTED` requires the new PS revision that carries the new values, with `change_history.eco_ref` pointing to this ECO |

## 3. Change event contract

The Impact Engine (later stage) receives a **validated change event**. Validated
means the documents passed validation. It does **not** mean the change is
approved.

An event is emitted only when all three hold:

1. The ECO revision is `RELEASED`, so its content is frozen.
2. The Workflow state is `UNDER_IMPACT_ASSESSMENT`.
3. A document-set manifest containing this ECO revision has been frozen with no
   `ERROR` (README §7).

The event carries:

| Field | Example |
|---|---|
| `eco_ref` | `ECO-1042@A` |
| `eco_content_hash` | SHA-256 of `ECO-1042@A.yaml` |
| `manifest_id` | The frozen manifest (ADR-0001) |

## 4. Structure

```
ECO document
├── header              (README §6; release approvals only)
├── request             (reason, requester, dates)
├── baseline            (the PS revision being changed)
├── changes[]           (one entry per parameter change)
├── declared_impacts[]  (requester's expectation; informational)
└── effectivity
```

### 4.1 `request`

| Field | Type | Required | Rule |
|---|---|---|---|
| `reason_for_change` | string | yes | Synthetic text |
| `requested_by_role` | role | yes | REF role |
| `requested_by_id` | user | yes | REF user holding that role |
| `date_raised` | date | yes | ISO 8601 |

The ECO number is the header `doc_id`, and the title is the header `title`.
Neither is repeated.

### 4.2 `baseline`

| Field | Type | Required | Rule |
|---|---|---|---|
| `product_spec` | document reference | yes | The PS revision in the manifest, e.g. `PS-CF3018@B` (V-16) |

### 4.3 `changes[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `change_id` | string | yes | `CHG-NN`, unique in the ECO |
| `parameter` | item reference | yes | e.g. `PS-CF3018@B#PARAM-STERIL-METHOD` |
| `variant_scope` | enum | yes | `ALL_ACTIVE` or `LISTED` |
| `variants` | list | if `LISTED` | Variant IDs. Must be absent for `ALL_ACTIVE` |
| `old_value` | any | yes | Must equal the baseline value for **every** variant in scope (V-06) |
| `new_value` | any | yes | Different from `old_value` and valid for the parameter (PS-04) |
| `rationale` | string | yes | |

`ALL_ACTIVE` is expanded to explicit variant IDs at load time, against the
baseline revision, and the expanded list is recorded in the impact run (D13).
If variants currently have different values, write one change line per group of
variants that share an `old_value`.

### 4.4 `declared_impacts[]` (informational)

The requester's expectation of what will be affected. It is **never** used to
narrow or widen the computed scope ("CODE decides scope"). Because it uses
references rather than free text, the engine can compare it with the computed
scope and show the difference to a reviewer.

| Field | Type | Required |
|---|---|---|
| `element_ref` | item reference to an LCS element | yes |
| `label_ref` | LCM label ID | no |
| `note` | string | no |

### 4.5 `effectivity`

| Field | Type | Required |
|---|---|---|
| `type` | enum `FIRST_LOT_AFTER_IMPLEMENTATION`, `FIXED_DATE` | yes |
| `date` | date | if `FIXED_DATE` |

## 5. Relationships and evidence

| Relationship | Evidence reference example |
|---|---|
| `HAS_CHANGE` (ECO → ChangeLine) | `ECO-1042@A#CHG-01` |
| `PROPOSES_CHANGE_TO` (ChangeLine → Parameter) | `ECO-1042@A#CHG-01` |

`PROPOSES_CHANGE_TO` is a proposal. It never changes the parameter's value in the graph.

## 6. ECO-specific validation rules

These add to README §7.3. Workflow rules (W-01 to W-05) and the event contract
(§3) are separate and are not document validation.

| Rule | Check | Severity |
|---|---|---|
| ECO-01 | `baseline.product_spec` is the PS revision in the manifest, with the same `product_ref` | ERROR |
| ECO-02 | `change_id`s unique; at most one change per (parameter, variant) | ERROR |
| ECO-03 | `changes[].parameter` resolves in the baseline revision (V-07) | ERROR |
| ECO-04 | `LISTED` has a non-empty `variants` list of `ACTIVE` baseline variants; `ALL_ACTIVE` has no `variants` | ERROR |
| ECO-05 | `old_value` equals the baseline value for every variant in scope (V-06) | ERROR |
| ECO-06 | `new_value` differs from `old_value` and passes PS-04 | ERROR |
| ECO-07 | At least one change line | ERROR |
| ECO-08 | Every `declared_impacts[].element_ref` resolves in the manifest's LCS revision | ERROR |
| ECO-09 | `requested_by_id` is a REF user holding `requested_by_role` | ERROR |

## 7. Demo content: ECO-1042, revision A

| Field | Value |
|---|---|
| Header status | `RELEASED` (the request is frozen; this says nothing about approval) |
| Workflow state (PostgreSQL, shown for context) | `UNDER_IMPACT_ASSESSMENT` |
| Baseline | `PS-CF3018@B` |
| Change | `CHG-01`: `PARAM-STERIL-METHOD`, `ALL_ACTIVE` (resolves to `VAR-CF3018-3.0x18`), `EO` → `RADIATION` |
| Declared impacts | `LCS-CF3018@B#LE-010` (sterilization symbol) only. This is deliberately incomplete, to show the declared-vs-computed difference |
| Effectivity | `FIRST_LOT_AFTER_IMPLEMENTATION` |

### Illustrative YAML (shape only)

```yaml
doc_id: ECO-1042
doc_type: ECO
title: Change sterilization method of CF-3018 from EO to radiation
revision: A
status: RELEASED
effective_date: 2026-11-04
product_ref: CF-3018
owner_role: MANUFACTURING_ENGINEER
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:            # release of the request document, not approval of the change
  - approval_id: APR-SYN-0001
    role: MANUFACTURING_ENGINEER
    approver_id: USR-SYN-07
    date: 2026-11-03
  - approval_id: APR-SYN-0002
    role: QUALITY
    approver_id: USR-SYN-02
    date: 2026-11-04
change_history:
  - revision: A
    date: 2026-11-04
    summary: Initial issue

request:
  reason_for_change: "Synthetic scenario: supplier consolidation of sterilization services"
  requested_by_role: MANUFACTURING_ENGINEER
  requested_by_id: USR-SYN-07
  date_raised: 2026-11-02

baseline:
  product_spec: PS-CF3018@B

changes:
  - change_id: CHG-01
    parameter: PS-CF3018@B#PARAM-STERIL-METHOD
    variant_scope: ALL_ACTIVE
    old_value: EO
    new_value: RADIATION
    rationale: "Synthetic rationale: move to radiation sterilization"

declared_impacts:
  - element_ref: LCS-CF3018@B#LE-010
    note: Sterilization symbol on carton and pouch

effectivity:
  type: FIRST_LOT_AFTER_IMPLEMENTATION
```

## 8. Negative test cases (for later validator tests)

| Variant of ECO-1042 | Expected result |
|---|---|
| `old_value: RADIATION` | Rejected by ECO-05 / V-06 |
| `new_value: STEAM` | Rejected by ECO-06 (not in `allowed_values`) |
| `new_value: EO` | Rejected by ECO-06 (no actual change) |
| `baseline: PS-CF3018@A` while the manifest pins `@B` | Rejected by ECO-01 / V-16 |
| `variant_scope: ALL_ACTIVE` with a `variants` list | Rejected by ECO-04 |
| `declared_impacts` pointing to `LE-099` | Rejected by ECO-08 |
| ECO header `status: IN_REVIEW` in a manifest | Rejected by V-04 (the request must be frozen) |
| Workflow: `APPROVED` without a completed impact run | Refused by Workflow rule W-02 |
