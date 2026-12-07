# 04 — Regulatory Traceability Matrix (RTM)

> **SYNTHETIC — NOT REAL DATA.** Every requirement below is a **synthetic
> placeholder**. None quotes, paraphrases or represents a real regulation or
> standard. The only regulatory source, `SRC-SYN-001`, is itself a placeholder
> ([REF](06-reference-data.md)). Market language scopes are demo assumptions,
> not statements of legal language requirements. Real requirements must be
> supplied and confirmed by Regulatory Affairs.

Shared conventions are defined in the [overview](README.md). This file adds
only what is specific to the Regulatory Traceability Matrix.

## 1. Purpose

The RTM is the **source of truth for why the label must say something, and
where**. It records:

- requirements, the (placeholder) source that defines each one, and the markets each applies in;
- which label elements satisfy each requirement, **per market**;
- which languages have been traced for each market.

Verifying a trace row confirms the **mapping** (this element addresses this
requirement in this market). It does not confirm that the requirement itself is
real or correct. That depends on the requirement's `source_status`.

| Item | Value |
|---|---|
| Doc ID | `RTM-CF3018` |
| `doc_type` | `REG_TRACE_MATRIX` |
| Owner role | `REGULATORY_AFFAIRS_LEAD` |
| Approver roles | `REGULATORY_AFFAIRS_LEAD`, `QUALITY` |

## 2. Structure

```
RTM document
├── header                    (README §6)
├── sources                   (document references: LCS and REF revisions)
├── market_language_scope[]   (languages traced per market)
├── requirements[]
└── trace_rows[]              (one row = requirement × market × element)
```

### 2.1 `sources`

| Field | Type | Required | Rule |
|---|---|---|---|
| `label_content` | document reference | yes | LCS revision in the manifest (V-16) |
| `reference_data` | document reference | yes | REF revision in the manifest (V-16) |

### 2.2 `market_language_scope[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `market` | REF market | yes | One entry per market used in any `applies_in` |
| `languages` | list of REF languages | yes | Languages this RTM has traced for the market (demo assumption) |

### 2.3 `requirements[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `req_id` | string | yes | README §4.3 |
| `requirement_version` | integer | yes | Starts at 1; incremented when the text changes |
| `text` | string | yes | Plain statement |
| `topic` | enum | yes | `STERILITY`, `SINGLE_USE`, `EXPIRY`, `STORAGE`, `IDENTIFICATION`, `OTHER` |
| `applies_in` | list of REF markets | yes | `APPLIES_IN` |
| `source_ref` | REF regulatory source | yes | `DEFINES` |
| `source_status` | enum | yes | `SYNTHETIC_PLACEHOLDER` or `CONFIRMED` |
| `assumed_source` | string | if `SYNTHETIC_PLACEHOLDER` | `"To be confirmed by Regulatory Affairs"` |
| `confirmed_by_role`, `confirmed_by_id`, `confirmed_on` | role, user, date | if `CONFIRMED` | Human only. No demo requirement is `CONFIRMED` |
| `effective_date` | date | yes | |

`source_status` must be shown next to every requirement in every report, so a
placeholder can never be presented as a real requirement.

### 2.4 `trace_rows[]`

Each row is one `SATISFIED_BY` relationship, scoped to one market.

| Field | Type | Required | Rule |
|---|---|---|---|
| `row_id` | string | yes | `ROW-NNN`, unique |
| `req_id` | string | yes | Existing requirement |
| `market` | REF market | yes | Must be in the requirement's `applies_in` |
| `element` | item reference | yes | LCS element, e.g. `LCS-CF3018@B#LE-010` |
| `verification` | block | yes | README §5.2 |

## 3. Relationships and evidence

| Relationship | Evidence reference example |
|---|---|
| `DEFINES` (Source → Requirement) | `RTM-CF3018@A#REQ-SYN-001` |
| `APPLIES_IN` (Requirement → Market) | `RTM-CF3018@A#REQ-SYN-001` |
| `SATISFIED_BY` (Requirement → Element, property `market`) | `RTM-CF3018@A#ROW-001` |
| Market language scope (used by V-13) | `RTM-CF3018@A#MKT-EU` |

## 4. RTM-specific validation rules

These add to README §7.3. Requirement and element coverage is checked by V-10
and V-11, using the coverage definition in README §5.4.

| Rule | Check | Severity |
|---|---|---|
| RTM-01 | `sources` are the LCS and REF revisions in the manifest, with the same `product_ref` (V-16) | ERROR |
| RTM-02 | `req_id` and `row_id` unique and match README §4.3 | ERROR |
| RTM-03 | `source_ref` resolves in REF. A `SYNTHETIC_PLACEHOLDER` requirement has `assumed_source`. A `CONFIRMED` requirement has the confirmation fields and a source that is not a placeholder | ERROR |
| RTM-04 | Every `trace_rows.market` is in its requirement's `applies_in` | ERROR |
| RTM-05 | No two trace rows share the same (requirement, market, element) | ERROR |
| RTM-06 | Every market in any `applies_in` has a `market_language_scope` entry; all markets and languages resolve in REF (V-17) | ERROR |

## 5. Demo content: RTM-CF3018, revision A

Sources: `LCS-CF3018@B`, `REF-LABELOPS@A`.

### Market language scope (demo assumptions)

| Market | Languages traced |
|---|---|
| `MKT-EU` | `LANG-en`, `LANG-de` |
| `MKT-US` | `LANG-en` |

`LANG-fr` is deliberately **not** traced for `MKT-EU`. The LCM has a French EU
IFU configuration (`CFG-008`), which produces the planned `UNMAPPED_GAP` (V-13).

### Requirements (all `SYNTHETIC_PLACEHOLDER`, source `SRC-SYN-001`, version 1, effective 2026-07-01)

| Requirement | Text | Topic | Applies in |
|---|---|---|---|
| `REQ-SYN-001` | The label shall indicate the sterilization method used. | STERILITY | EU, US |
| `REQ-SYN-002` | The label shall indicate that the device is for single use. | SINGLE_USE | EU, US |
| `REQ-SYN-003` | The label shall show an expiry date. | EXPIRY | EU, US |
| `REQ-SYN-004` | The label shall state storage conditions. | STORAGE | EU, US |

### Trace rows (all VERIFIED by `USR-SYN-06`, `REGULATORY_AFFAIRS_SPECIALIST`, 2026-06-25)

| Row | Requirement | Market | Element |
|---|---|---|---|
| ROW-001 | REQ-SYN-001 | MKT-EU | LE-010 |
| ROW-002 | REQ-SYN-001 | MKT-EU | LE-011 |
| ROW-003 | REQ-SYN-001 | MKT-US | LE-010 |
| ROW-004 | REQ-SYN-001 | MKT-US | LE-011 |
| ROW-005 | REQ-SYN-002 | MKT-EU | LE-012 |
| ROW-006 | REQ-SYN-002 | MKT-US | LE-012 |
| ROW-007 | REQ-SYN-002 | MKT-EU | LE-015 |
| ROW-008 | REQ-SYN-002 | MKT-US | LE-015 |
| ROW-009 | REQ-SYN-003 | MKT-EU | LE-013 |
| ROW-010 | REQ-SYN-003 | MKT-US | LE-013 |
| ROW-011 | REQ-SYN-004 | MKT-EU | LE-014 |
| ROW-012 | REQ-SYN-004 | MKT-US | LE-014 |

Coverage checks:

- V-10: every element `LE-010` to `LE-015` is covered by at least one non-`REJECTED` row.
- V-11: every requirement is covered in both markets.

### Illustrative YAML (shape only)

```yaml
doc_id: RTM-CF3018
doc_type: REG_TRACE_MATRIX
title: CardioFlow Coronary Stent — Regulatory Traceability Matrix
revision: A
status: RELEASED
effective_date: 2026-07-01
product_ref: CF-3018
owner_role: REGULATORY_AFFAIRS_LEAD
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - approval_id: APR-SYN-0001
    role: REGULATORY_AFFAIRS_LEAD
    approver_id: USR-SYN-04
    date: 2026-06-28
  - approval_id: APR-SYN-0002
    role: QUALITY
    approver_id: USR-SYN-02
    date: 2026-06-29
change_history:
  - revision: A
    date: 2026-07-01
    summary: Initial release

sources:
  label_content: LCS-CF3018@B
  reference_data: REF-LABELOPS@A

market_language_scope:
  - market: MKT-EU
    languages: [LANG-en, LANG-de]
  - market: MKT-US
    languages: [LANG-en]

requirements:
  - req_id: REQ-SYN-001
    requirement_version: 1
    text: The label shall indicate the sterilization method used.
    topic: STERILITY
    applies_in: [MKT-EU, MKT-US]
    source_ref: SRC-SYN-001
    source_status: SYNTHETIC_PLACEHOLDER
    assumed_source: "To be confirmed by Regulatory Affairs"
    effective_date: 2026-07-01
  # ... REQ-SYN-002 to REQ-SYN-004

trace_rows:
  - row_id: ROW-001
    req_id: REQ-SYN-001
    market: MKT-EU
    element: LCS-CF3018@B#LE-010
    verification:
      status: VERIFIED
      origin: HUMAN
      reviewer_role: REGULATORY_AFFAIRS_SPECIALIST
      reviewer_id: USR-SYN-06
      reviewed_on: 2026-06-25
  # ... ROW-002 to ROW-012
```

## 6. What this means for ECO-1042

- The changed elements `LE-010` and `LE-011` satisfy `REQ-SYN-001` in `MKT-EU`
  (`ROW-001`, `ROW-002`) and `MKT-US` (`ROW-003`, `ROW-004`). Both markets are in scope.
- `LE-014` (`REVIEW_REQUIRED`) satisfies `REQ-SYN-004` in both markets
  (`ROW-011`, `ROW-012`). `REQ-SYN-004` is reported as **potential scope**. It
  becomes definite only if a reviewer confirms `LE-014/DF-02`.
- Every requirement in the report is shown as `SYNTHETIC_PLACEHOLDER`.
