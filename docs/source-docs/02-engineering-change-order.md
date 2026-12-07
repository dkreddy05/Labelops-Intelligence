# 02 — Engineering Change Order (ECO)

> **SYNTHETIC — NOT REAL DATA.** ECO-1042 and all values below are illustrative
> prototypes. They describe no real product, manufacturer or change.

Shared conventions are defined in the [overview](README.md). This file only
adds what is specific to the Engineering Change Order.

## 1. Purpose

The ECO is the **source of truth for what is changing**. It names one or more
Product Specification parameters, their current value and their proposed value.

The ECO is the input that starts an impact run. When an ECO passes validation
in the state `UNDER_IMPACT_ASSESSMENT`, the system emits a **validated product
change event** to the Impact Engine (a later stage). The event carries only the
ECO's evidence reference (`ECO-1042@A`); the engine reads everything else from
the documents.

| Item | Value |
|---|---|
| Doc ID | `ECO-1042` |
| `doc_type` | `ECO` |
| Owner (role) | Change requester (Engineering) |
| Approvers (roles) | Change Control Board: Engineering, Quality, Regulatory Affairs, Labeling |

## 2. Two kinds of status

An ECO carries two different statuses. They answer different questions:

| Field | Question | Values |
|---|---|---|
| Header `status` | Is *this revision of the ECO document* final? | `DRAFT`, `IN_REVIEW`, `RELEASED`, `SUPERSEDED` (README §6) |
| `eco_state` | Where is *the change itself* in its lifecycle? | See below |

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

- Every transition is made by a **human** role and recorded in `state_history`.
- The Impact Engine and any AI component can **read** `eco_state`, but must
  never change it. In particular, they can never set `APPROVED` or `IMPLEMENTED`.

## 3. Structure

```
ECO document
├── header             (common header, see README §6)
├── eco                (identity, reason, state)
├── baseline           (the PS revision being changed)
├── changes[]          (one entry per parameter change)
├── declared_impacts[] (optional, the requester's own expectations; informational only)
└── state_history[]    (human-made lifecycle transitions)
```

### 3.1 `eco`

| Field | Type | Required | Rule |
|---|---|---|---|
| `eco_number` | string | yes | Equals `doc_id` (`ECO-1042`) |
| `title` | string | yes | Short summary |
| `reason_for_change` | string | yes | Why the change is needed (synthetic text) |
| `requested_by_role` | string | yes | Role, not a real person |
| `date_raised` | date | yes | ISO 8601 |
| `eco_state` | enum | yes | See §2 |
| `target_effectivity` | string | no | e.g. `"First production lot after implementation"` |

### 3.2 `baseline`

| Field | Type | Required | Rule |
|---|---|---|---|
| `product_spec` | evidence ref | yes | Must point to a `RELEASED` PS revision, e.g. `PS-CF3018@B` |

### 3.3 `changes[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `change_id` | string | yes | `CHG-<NN>`, unique in the ECO |
| `parameter` | evidence ref | yes | A PS parameter in the baseline revision, e.g. `PS-CF3018@B#PARAM-STERIL-METHOD` |
| `variants` | list | yes | `variant_id`s or `[ALL]`; must lie within the parameter's `applies_to` |
| `old_value` | any | yes | Must equal the parameter's value in the baseline (V-06) |
| `new_value` | any | yes | Must differ from `old_value` and be valid for the parameter (PS-04) |
| `rationale` | string | yes | Why this specific value changes |

### 3.4 `declared_impacts[]` (optional, informational)

The requester may note which labels they *expect* to be affected. Following
"CODE decides scope", this list is **never used to narrow or widen the
impact scope**. The Impact Engine computes scope from the graph and reports any
difference between declared and computed impact, so a reviewer can see it.

| Field | Type | Required |
|---|---|---|
| `description` | string | yes |
| `element_ref` | evidence ref | no |

### 3.5 `state_history[]`

| Field | Type | Required |
|---|---|---|
| `from_state` | enum | yes (except the first entry) |
| `to_state` | enum | yes |
| `changed_by_role` | string | yes |
| `changed_on` | date | yes |
| `comment` | string | no |

## 4. Evidence references produced by the ECO

| Target | Example |
|---|---|
| The ECO (as an impact-run input) | `ECO-1042@A` |
| A change line (`MODIFIES` relationship) | `ECO-1042@A#CHG-01` |

## 5. ECO-specific validation rules

These rules add to the cross-document rules V-01 to V-15 in the README.

| Rule | Check | Severity |
|---|---|---|
| ECO-01 | `eco.eco_number` equals `doc_id` | ERROR |
| ECO-02 | `baseline.product_spec` resolves to a `RELEASED` PS revision with the same `product_ref` | ERROR |
| ECO-03 | `change_id`s unique; at most one change per parameter per ECO | ERROR |
| ECO-04 | `changes[].parameter` resolves within the baseline revision (V-07) | ERROR |
| ECO-05 | `old_value` equals the baseline value (V-06) | ERROR |
| ECO-06 | `new_value` differs from `old_value` and passes PS-04 for that parameter | ERROR |
| ECO-07 | `variants` is a subset of the parameter's `applies_to` | ERROR |
| ECO-08 | `state_history` is a valid path through the §2 diagram; every entry has a human role and date | ERROR |
| ECO-09 | `eco_state` equals the last `state_history.to_state` | ERROR |
| ECO-10 | `APPROVED` / `IMPLEMENTED` require CCB approvals in the header | ERROR |
| ECO-11 | A change event is emitted only when `eco_state` is `UNDER_IMPACT_ASSESSMENT` and all rules pass | ERROR |
| ECO-12 | At least one change | ERROR |

## 6. Demo content: ECO-1042, revision A

| Field | Value |
|---|---|
| Header status | `IN_REVIEW` (allowed by V-04 because this is the ECO under evaluation) |
| `eco_state` | `UNDER_IMPACT_ASSESSMENT` |
| Baseline | `PS-CF3018@B` |
| Change | `CHG-01`: `PARAM-STERIL-METHOD`, variants `[ALL]`, `EO` → `RADIATION` |
| Declared impacts | "Sterilization symbol on carton and pouch" (deliberately incomplete, to show a declared-vs-computed difference) |

### Illustrative YAML (shape only)

```yaml
doc_id: ECO-1042
doc_type: ECO
title: Change sterilization method of CF-3018 from EO to radiation
revision: A
status: IN_REVIEW
product_ref: CF-3018
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals: []
change_history:
  - revision: A
    date: 2026-11-02
    summary: Initial issue

eco:
  eco_number: ECO-1042
  title: Sterilization method change, EO to radiation
  reason_for_change: "Synthetic scenario: supplier consolidation of sterilization services"
  requested_by_role: Manufacturing Engineer
  date_raised: 2026-11-02
  eco_state: UNDER_IMPACT_ASSESSMENT
  target_effectivity: "First production lot after implementation"

baseline:
  product_spec: PS-CF3018@B

changes:
  - change_id: CHG-01
    parameter: PS-CF3018@B#PARAM-STERIL-METHOD
    variants: [ALL]
    old_value: EO
    new_value: RADIATION
    rationale: "Synthetic rationale: move to radiation sterilization"

declared_impacts:
  - description: Sterilization symbol on carton and pouch

state_history:
  - to_state: PROPOSED
    changed_by_role: Manufacturing Engineer
    changed_on: 2026-11-02
  - from_state: PROPOSED
    to_state: UNDER_IMPACT_ASSESSMENT
    changed_by_role: Change Control Board Chair
    changed_on: 2026-11-05
```

## 7. Negative test cases (for later validator tests)

| Variant of ECO-1042 | Expected result |
|---|---|
| `old_value: RADIATION` | Rejected by ECO-05 / V-06 (does not match baseline) |
| `new_value: STEAM` | Rejected by ECO-06 (not in `allowed_values`) |
| `new_value: EO` | Rejected by ECO-06 (no actual change) |
| `baseline: PS-CF3018@A` (superseded) | Rejected by ECO-02 |
| `eco_state: APPROVED` without approvals | Rejected by ECO-10 |
| `state_history` jumping `PROPOSED` → `APPROVED` | Rejected by ECO-08 |
