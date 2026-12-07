# 04 — Regulatory Traceability Matrix (RTM)

> **SYNTHETIC — NOT REAL DATA.** Every requirement below is a **synthetic
> placeholder**. None of them quotes, paraphrases or claims to represent a real
> regulation or standard. Market language lists are demo assumptions, not
> statements of legal language requirements. Real requirements must be supplied
> and confirmed by Regulatory Affairs.

Shared conventions are defined in the [overview](README.md). This file only
adds what is specific to the Regulatory Traceability Matrix.

## 1. Purpose

The RTM is the **source of truth for why the label must say something, and
where**. It records:

- the labeling requirements (synthetic placeholders here) and the markets each applies in (`APPLIES_IN`)
- which label elements satisfy each requirement (`SATISFIED_BY`)
- which languages are covered for each market

The Impact Engine (a later stage) will use the RTM to say *which requirements
and markets* a change touches, and to find labels with no regulatory mapping.

| Item | Value |
|---|---|
| Doc ID | `RTM-CF3018` |
| `doc_type` | `REG_TRACE_MATRIX` |
| Owner (role) | Regulatory Affairs |
| Approvers (roles) | Regulatory Affairs lead, Quality |

## 2. Structure

```
RTM document
├── header           (common header, see README §6)
├── label_content    (the LCS revision this RTM traces to)
├── markets[]        (markets and the languages covered for each)
├── requirements[]   (synthetic requirements and their markets)
└── trace_rows[]     (one row = requirement × market × satisfying element)
```

### 2.1 `label_content`

| Field | Type | Required | Rule |
|---|---|---|---|
| `label_content` | evidence ref | yes | A `RELEASED` LCS revision, e.g. `LCS-CF3018@B` |

### 2.2 `markets[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `market_id` | string | yes | `MKT-<code>`, unique |
| `name` | string | yes | |
| `languages_in_scope` | list | yes | `LANG-<ISO 639-1>` codes this RTM covers for the market (demo assumption) |

### 2.3 `requirements[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `req_id` | string | yes | `REQ-SYN-<NNN>`, unique |
| `text` | string | yes | Plain statement of the placeholder requirement |
| `topic` | enum | yes | `STERILITY`, `SINGLE_USE`, `EXPIRY`, `STORAGE`, `IDENTIFICATION`, `OTHER` |
| `applies_in` | list | yes | `market_id`s (the `APPLIES_IN` relationship) |
| `source_status` | enum | yes | `SYNTHETIC_PLACEHOLDER` or `CONFIRMED` |
| `assumed_source` | string | yes | For placeholders: `"To be confirmed by Regulatory Affairs"` |
| `confirmed_by_role` / `confirmed_on` | string / date | if `CONFIRMED` | A human role. No requirement in this demo is `CONFIRMED`. |

`source_status` exists so the system can never present a placeholder as a
real requirement. Reports must display it next to every requirement.

### 2.4 `trace_rows[]`

Each row is one `SATISFIED_BY` relationship for one market.

| Field | Type | Required | Rule |
|---|---|---|---|
| `row_id` | string | yes | `ROW-<NNN>`, unique |
| `req_id` | string | yes | Existing requirement |
| `market_id` | string | yes | Must be in the requirement's `applies_in` |
| `element` | evidence ref | yes | LCS element, e.g. `LCS-CF3018@B#LE-010` |
| `verification` | block | yes | Shared verification block (README §5) |

## 3. Evidence references produced by the RTM

| Target | Example |
|---|---|
| A requirement (`APPLIES_IN`) | `RTM-CF3018@A#REQ-SYN-001` |
| A trace row (`SATISFIED_BY`) | `RTM-CF3018@A#ROW-001` |
| Market language coverage | `RTM-CF3018@A#MKT-EU` |

## 4. RTM-specific validation rules

These rules add to the cross-document rules V-01 to V-15 in the README.

| Rule | Check | Severity |
|---|---|---|
| RTM-01 | `label_content` resolves to a `RELEASED` LCS revision with the same `product_ref` | ERROR |
| RTM-02 | `market_id`, `req_id` and `row_id` unique; IDs match README §4 patterns | ERROR |
| RTM-03 | Every requirement has `source_status`; a `SYNTHETIC_PLACEHOLDER` has an `assumed_source` | ERROR |
| RTM-04 | `CONFIRMED` requires `confirmed_by_role` and `confirmed_on` (a human) | ERROR |
| RTM-05 | Every `trace_rows.market_id` is in its requirement's `applies_in` | ERROR |
| RTM-06 | Every (requirement, market) pair in `applies_in` has at least one non-`REJECTED` trace row | GAP |
| RTM-07 | Every `languages_in_scope` entry is a valid ISO 639-1 code | ERROR |

RTM-06 is a per-market version of README V-11. A requirement satisfied in
one market but not traced in another is a gap, not silently assumed covered.

## 5. Demo content: RTM-CF3018, revision A

Based on `LCS-CF3018@B`.

### Markets (demo assumptions)

| Market | Languages in scope |
|---|---|
| `MKT-EU` (European Union) | `LANG-en`, `LANG-de` |
| `MKT-US` (United States) | `LANG-en` |

`LANG-fr` is deliberately **not** in scope for `MKT-EU`. The LCM contains a
French EU IFU, which produces the planned `UNMAPPED_GAP` (README V-13).

### Requirements (all `SYNTHETIC_PLACEHOLDER`)

| Requirement | Text | Topic | Applies in |
|---|---|---|---|
| `REQ-SYN-001` | The label shall indicate the sterilization method used. | STERILITY | EU, US |
| `REQ-SYN-002` | The label shall indicate that the device is for single use. | SINGLE_USE | EU, US |
| `REQ-SYN-003` | The label shall show an expiry date. | EXPIRY | EU, US |
| `REQ-SYN-004` | The label shall state storage conditions. | STORAGE | EU, US |

### Trace rows

| Row | Requirement | Market | Element | Verification |
|---|---|---|---|---|
| ROW-001 | REQ-SYN-001 | EU | LE-010 | VERIFIED |
| ROW-002 | REQ-SYN-001 | EU | LE-011 | VERIFIED |
| ROW-003 | REQ-SYN-001 | US | LE-010 | VERIFIED |
| ROW-004 | REQ-SYN-001 | US | LE-011 | VERIFIED |
| ROW-005 | REQ-SYN-002 | EU | LE-012 | VERIFIED |
| ROW-006 | REQ-SYN-002 | US | LE-012 | VERIFIED |
| ROW-007 | REQ-SYN-002 | EU | LE-015 | VERIFIED |
| ROW-008 | REQ-SYN-002 | US | LE-015 | VERIFIED |
| ROW-009 | REQ-SYN-003 | EU | LE-013 | VERIFIED |
| ROW-010 | REQ-SYN-003 | US | LE-013 | VERIFIED |
| ROW-011 | REQ-SYN-004 | EU | LE-014 | VERIFIED |
| ROW-012 | REQ-SYN-004 | US | LE-014 | VERIFIED |

V-10 check: every LCS element (LE-010 to LE-015) is satisfied by at least one
requirement. V-11 / RTM-06 check: every requirement is traced in both markets.

### Illustrative YAML (shape only)

```yaml
doc_id: RTM-CF3018
doc_type: REG_TRACE_MATRIX
title: CardioFlow Coronary Stent — Regulatory Traceability Matrix
revision: A
status: RELEASED
effective_date: 2026-07-01
product_ref: CF-3018
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - role: Regulatory Affairs Lead
    name: "Synthetic Approver 5"
    date: 2026-06-28
  - role: Quality
    name: "Synthetic Approver 2"
    date: 2026-06-29
change_history:
  - revision: A
    date: 2026-07-01
    summary: Initial release

label_content: LCS-CF3018@B

markets:
  - market_id: MKT-EU
    name: European Union
    languages_in_scope: [LANG-en, LANG-de]
  - market_id: MKT-US
    name: United States
    languages_in_scope: [LANG-en]

requirements:
  - req_id: REQ-SYN-001
    text: The label shall indicate the sterilization method used.
    topic: STERILITY
    applies_in: [MKT-EU, MKT-US]
    source_status: SYNTHETIC_PLACEHOLDER
    assumed_source: "To be confirmed by Regulatory Affairs"
  # ... REQ-SYN-002 to REQ-SYN-004

trace_rows:
  - row_id: ROW-001
    req_id: REQ-SYN-001
    market_id: MKT-EU
    element: LCS-CF3018@B#LE-010
    verification:
      status: VERIFIED
      reviewer_role: Regulatory Affairs Specialist
      reviewed_on: 2026-06-25
      origin: HUMAN
  # ... ROW-002 to ROW-012
```

## 6. What this means for ECO-1042

- The changed elements LE-010 and LE-011 satisfy `REQ-SYN-001` in **EU and US**,
  so both markets are in scope.
- LE-014 (`REVIEW_REQUIRED`) is linked to `REQ-SYN-004` in both markets. If a
  reviewer confirms its link to the sterilization method, that requirement
  joins the scope too.
- Every requirement in the report is shown as `SYNTHETIC_PLACEHOLDER`.
