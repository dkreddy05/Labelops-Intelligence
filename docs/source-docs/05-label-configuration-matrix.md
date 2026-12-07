# 05 — Label Configuration Matrix (LCM)

> **SYNTHETIC — NOT REAL DATA.** All label items, artwork references and
> configurations below are illustrative prototypes.

Shared conventions are defined in the [overview](README.md). This file only
adds what is specific to the Label Configuration Matrix.

## 1. Purpose

The LCM is the **source of truth for where each label element physically
appears**. Each row is one label item (a carton label, a pouch label or an IFU)
and states:

- which variants, markets and languages it is used for
- which artwork revision it currently uses
- which label elements it contains

The LCS says *what* an element is. The LCM says *which physical labels* will
need new artwork when that element changes.

| Item | Value |
|---|---|
| Doc ID | `LCM-CF3018` |
| `doc_type` | `LABEL_CONFIG_MATRIX` |
| Owner (role) | Labeling / Artwork |
| Approvers (roles) | Labeling lead, Quality |

## 2. Structure

```
LCM document
├── header         (common header, see README §6)
├── sources        (the PS, LCS and RTM revisions this matrix is built on)
└── label_items[]  (one row per physical label / IFU)
```

### 2.1 `sources`

| Field | Type | Required | Rule |
|---|---|---|---|
| `product_spec` | evidence ref | yes | `RELEASED` PS revision |
| `label_content` | evidence ref | yes | `RELEASED` LCS revision |
| `traceability` | evidence ref | yes | `RELEASED` RTM revision |

### 2.2 `label_items[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `label_id` | string | yes | `LBL-<type>-<NNN>`, unique |
| `label_type` | enum | yes | `CARTON`, `POUCH`, `IFU` |
| `status` | enum | yes | `ACTIVE`, `OBSOLETE` |
| `variants` | list | yes | PS `variant_id`s (`FOR_VARIANT`) |
| `markets` | list | yes | `market_id`s (`FOR_MARKET`). A shared label may serve several markets. |
| `languages` | list | yes | `LANG-` codes (`IN_LANGUAGE`). A multilingual label lists several. |
| `artwork_ref` | string | yes | Synthetic artwork ID with revision, e.g. `ART-SYN-0101@C` |
| `elements` | list | yes | LCS element evidence refs (`CONTAINS`) |

These are structural links in a released, approved document. They need no
per-link verification block (README §5).

## 3. Evidence references produced by the LCM

| Target | Example |
|---|---|
| A label item and all its links | `LCM-CF3018@A#LBL-IFU-002` |

## 4. LCM-specific validation rules

These rules add to the cross-document rules V-01 to V-15 in the README.

| Rule | Check | Severity |
|---|---|---|
| LCM-01 | All three `sources` resolve to `RELEASED` revisions; the RTM's `label_content` equals the LCM's `label_content` | ERROR |
| LCM-02 | `label_id`s unique and matching `label_type` (`LBL-IFU-…` must be `IFU`) | ERROR |
| LCM-03 | `variants` exist in PS; `markets` exist in RTM; `elements` exist in LCS | ERROR |
| LCM-04 | `artwork_ref` present, with a revision | ERROR |
| LCM-05 | Every (market, language) pair of an `ACTIVE` label is in that market's RTM `languages_in_scope` (V-13) | GAP |
| LCM-06 | Every LCS element appears on at least one `ACTIVE` label (V-12) | GAP |
| LCM-07 | Every `ACTIVE` PS variant has at least one `ACTIVE` label (V-14) | GAP |
| LCM-08 | A `translatable: false` element is allowed on any label. A `translatable: true` element on a label in a non-master language needs a translation (checked later by the Translation module). | — (informational) |

## 5. Demo content: LCM-CF3018, revision A

Sources: `PS-CF3018@B`, `LCS-CF3018@B`, `RTM-CF3018@A`. All labels apply to
`VAR-CF3018-3.0x18` and are `ACTIVE`.

| Label | Type | Markets | Languages | Artwork | Elements |
|---|---|---|---|---|---|
| `LBL-CARTON-001` | CARTON | EU | en, de | `ART-SYN-0101@C` | LE-010, 011, 012, 013, 014, 015 |
| `LBL-CARTON-002` | CARTON | US | en | `ART-SYN-0102@B` | LE-010, 011, 012, 013, 014, 015 |
| `LBL-POUCH-001` | POUCH | EU, US | en | `ART-SYN-0201@B` | LE-010, 012, 013 |
| `LBL-IFU-001` | IFU | EU | en, de | `ART-SYN-0301@D` | LE-011, 012, 014, 015 |
| `LBL-IFU-002` | IFU | EU | **fr** | `ART-SYN-0302@A` | LE-011, 012, 014, 015 |
| `LBL-IFU-003` | IFU | US | en | `ART-SYN-0303@B` | LE-011, 012, 014, 015 |

Validation outcome for this document set, independent of any ECO:

| Rule | Result |
|---|---|
| LCM-05 / V-13 | **GAP**: `LBL-IFU-002` uses (`MKT-EU`, `LANG-fr`), which is not in RTM `languages_in_scope` for `MKT-EU` |
| LCM-06 / V-12 | Pass: every element LE-010 to LE-015 appears on at least one label |
| LCM-07 / V-14 | Pass |

### Illustrative YAML (shape only)

```yaml
doc_id: LCM-CF3018
doc_type: LABEL_CONFIG_MATRIX
title: CardioFlow Coronary Stent — Label Configuration Matrix
revision: A
status: RELEASED
effective_date: 2026-07-15
product_ref: CF-3018
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - role: Labeling Lead
    name: "Synthetic Approver 3"
    date: 2026-07-12
  - role: Quality
    name: "Synthetic Approver 2"
    date: 2026-07-13
change_history:
  - revision: A
    date: 2026-07-15
    summary: Initial release

sources:
  product_spec: PS-CF3018@B
  label_content: LCS-CF3018@B
  traceability: RTM-CF3018@A

label_items:
  - label_id: LBL-IFU-002
    label_type: IFU
    status: ACTIVE
    variants: [VAR-CF3018-3.0x18]
    markets: [MKT-EU]
    languages: [LANG-fr]
    artwork_ref: ART-SYN-0302@A
    elements:
      - LCS-CF3018@B#LE-011
      - LCS-CF3018@B#LE-012
      - LCS-CF3018@B#LE-014
      - LCS-CF3018@B#LE-015
  # ... remaining label items as in the table above
```

## 6. Expected impact of ECO-1042 (test oracle)

This section consolidates all five documents into the result the future Impact
Engine should produce for ECO-1042 (`PARAM-STERIL-METHOD`: `EO` → `RADIATION`).
It is the reference the engine's automated tests will be written against. The
exact classification rules will be designed in `docs/impact-engine/`. If they
change this outcome, this table must be updated deliberately, not silently.

### 6.1 Evidence path (example)

```
ECO-1042@A#CHG-01
  → MODIFIES      PS-CF3018@B#PARAM-STERIL-METHOD
  ← DERIVED_FROM  LCS-CF3018@B#LE-011        (VERIFIED)
  ← CONTAINS      LCM-CF3018@A#LBL-IFU-001   (MKT-EU; LANG-en, LANG-de; ART-SYN-0301@D)
  ← SATISFIED_BY  RTM-CF3018@A#ROW-002       (REQ-SYN-001, MKT-EU, VERIFIED)
```

### 6.2 Findings

| Finding | Subject | Labels / artwork affected | Requirement / markets | Languages | Why |
|---|---|---|---|---|---|
| `MUST_CHANGE` | LE-010 Sterilization symbol | CARTON-001 (`ART-SYN-0101@C`), CARTON-002 (`0102@B`), POUCH-001 (`0201@B`) | REQ-SYN-001 / EU, US | en, de | VERIFIED `DERIVED_FROM` link |
| `MUST_CHANGE` | LE-011 Sterilization statement | CARTON-001, CARTON-002, IFU-001 (`0301@D`), IFU-002 (`0302@A`), IFU-003 (`0303@B`) | REQ-SYN-001 / EU, US | en, de, fr | VERIFIED `DERIVED_FROM` link |
| `REVIEW_REQUIRED` | LE-014 Storage statement | CARTON-001, CARTON-002, IFU-001, IFU-002, IFU-003 | REQ-SYN-004 / EU, US | en, de, fr | Link is UNVERIFIED (AI-suggested) |
| `UNMAPPED_GAP` | LBL-IFU-002 (`MKT-EU`, `LANG-fr`) | IFU-002 | None for `LANG-fr` in EU | fr | Contains a must-change element but has no RTM coverage for its language (V-13) |

### 6.3 Also reported (not findings)

| Item | Report entry |
|---|---|
| LE-015 → `PARAM-STERIL-METHOD` | Excluded link: REJECTED by Regulatory Affairs Specialist on 2026-06-11, with its rationale |
| Declared vs computed impact | ECO declared only "symbol on carton and pouch". Computed scope also includes LE-011 on all cartons and IFUs, and LE-014 for review. |
| Requirement status | All requirements shown as `SYNTHETIC_PLACEHOLDER` |
| Not affected | LE-012, LE-013 (no link to the changed parameter) |
| Versions used | PS@B, ECO-1042@A, LCS@B, RTM@A, LCM@A, plus graph and ruleset versions (recorded by the engine) |

Every affected label (all six) needs human review before release. The engine
only reports; Authoring, Compliance, Translation, Artwork Verification and
Workflow act on the report, and humans authorize.
