# 05 — Label Configuration Matrix (LCM)

> **SYNTHETIC — NOT REAL DATA.** All labels, label revisions, artwork references
> and configurations below are illustrative prototypes.

Shared conventions are defined in the [overview](README.md). This file adds
only what is specific to the Label Configuration Matrix.

## 1. Purpose

The LCM is the **source of truth for which physical label revision is used
where**. It separates three things that are easily confused:

| Entity | Question it answers | Example |
|---|---|---|
| **Label** | Which physical label or IFU exists? | `LBL-IFU-002` |
| **Label revision** | Which version of it, with which elements and artwork? Revisions are kept as history (decision D5) | `LBL-IFU-002/REV-A` |
| **Label configuration** | Which revision is used for which variant, market, language and packaging? | `CFG-008` |

The LCS says *what* an element is. The LCM says *which current label revisions,
in which configurations*, need new artwork when that element changes.

| Item | Value |
|---|---|
| Doc ID | `LCM-CF3018` |
| `doc_type` | `LABEL_CONFIG_MATRIX` |
| Owner role | `LABELING_LEAD` |
| Approver roles | `LABELING_LEAD`, `QUALITY` |

## 2. Structure

```
LCM document
├── header             (README §6)
├── sources            (document references: PS, LCS, RTM, REF revisions)
├── labels[]
├── label_revisions[]
└── configurations[]
```

### 2.1 `sources`

| Field | Type | Required | Rule |
|---|---|---|---|
| `product_spec`, `label_content`, `traceability`, `reference_data` | document references | yes | All equal to the revisions in the manifest (V-16) |

### 2.2 `labels[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `label_id` | string | yes | README §4.3 |
| `name` | string | yes | |
| `document_kind` | enum | yes | `LABEL` (printed label) or `IFU` (instructions for use) |
| `status` | enum | yes | `ACTIVE`, `INACTIVE` |

### 2.3 `label_revisions[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `label_id` | string | yes | Existing label |
| `revision_id` | string | yes | `REV-X`, unique within the label; locator `LBL-…/REV-X` |
| `status` | enum | yes | `CURRENT`, `SUPERSEDED` |
| `supersedes` | string | no | Earlier `revision_id` of the same label (`SUPERSEDES`) |
| `artwork_id` | string | yes | `ART-SYN-NNNN` (artwork system; not an evidence reference) |
| `artwork_revision` | string | yes | `A`–`Z` |
| `renders_content_of` | document reference | yes | The LCS revision this artwork renders |
| `elements` | list of item references | yes | LCS elements (`CONTAINS`) |
| `effective_date` | date | yes | |

### 2.4 `configurations[]`

One entry per (variant, market, language, packaging) combination. Pairs are
explicit; nothing is implied by cross product.

| Field | Type | Required | Rule |
|---|---|---|---|
| `config_id` | string | yes | `CFG-NNN`, unique |
| `variant` | PS variant ID | yes | `CONFIGURES` |
| `market` | REF market | yes | `FOR_MARKET` |
| `language` | REF language | yes | `IN_LANGUAGE` |
| `packaging` | REF packaging | yes | `USES_PACKAGING`. For an IFU, the packaging it is placed in |
| `label_revision` | locator `LBL-…/REV-X` | yes | `USES_REVISION` |
| `status` | enum | yes | `ACTIVE`, `INACTIVE` |

## 3. Relationships and evidence

| Relationship | Evidence reference example |
|---|---|
| `HAS_REVISION`, `SUPERSEDES`, `CONTAINS` | `LCM-CF3018@A#LBL-CARTON-001/REV-C` |
| `CONFIGURES`, `FOR_MARKET`, `IN_LANGUAGE`, `USES_PACKAGING`, `USES_REVISION` | `LCM-CF3018@A#CFG-008` |

Each link is identified by (evidence reference, relationship type, target),
for example (`LCM-CF3018@A#CFG-008`, `IN_LANGUAGE`, `LANG-fr`).

## 4. LCM-specific validation rules

These add to README §7.3 (coverage rules V-12, V-13 and V-14 apply here).

| Rule | Check | Severity |
|---|---|---|
| LCM-01 | All four `sources` equal the manifest revisions (V-16) | ERROR |
| LCM-02 | `label_id`, `config_id` unique; `revision_id` unique per label; all match README §4.3 | ERROR |
| LCM-03 | References resolve: variants in PS, elements in LCS, markets, languages and packaging in REF (V-17) | ERROR |
| LCM-04 | Every `ACTIVE` label has exactly one `CURRENT` revision; `supersedes` points to an existing earlier revision of the same label | ERROR |
| LCM-05 | Every `ACTIVE` configuration uses the `CURRENT` revision of an `ACTIVE` label | ERROR |
| LCM-06 | No two configurations share the same (variant, market, language, packaging, label) | ERROR |
| LCM-07 | `artwork_id` and `artwork_revision` present on every revision | ERROR |
| LCM-08 | A `translatable` element in a configuration whose language is not `LANG-en` needs a translation from the Translation module | INFO |

## 5. Demo content: LCM-CF3018, revision A

Sources: `PS-CF3018@B`, `LCS-CF3018@B`, `RTM-CF3018@A`, `REF-LABELOPS@A`.
All labels and configurations are `ACTIVE`. Every configuration uses variant
`VAR-CF3018-3.0x18`.

### Labels and revisions

| Label | Kind | Revision | Status | Artwork | Renders | Elements |
|---|---|---|---|---|---|---|
| `LBL-CARTON-001` | LABEL | `REV-B` | SUPERSEDED | `ART-SYN-0101` rev B | `LCS-CF3018@B` | LE-010, 011, 012, 013, 014, 015 |
| `LBL-CARTON-001` | LABEL | `REV-C` (supersedes `REV-B`; layout correction) | CURRENT | `ART-SYN-0101` rev C | `LCS-CF3018@B` | LE-010, 011, 012, 013, 014, 015 |
| `LBL-CARTON-002` | LABEL | `REV-B` | CURRENT | `ART-SYN-0102` rev B | `LCS-CF3018@B` | LE-010, 011, 012, 013, 014, 015 |
| `LBL-POUCH-001` | LABEL | `REV-B` | CURRENT | `ART-SYN-0201` rev B | `LCS-CF3018@B` | LE-010, 012, 013 |
| `LBL-IFU-001` | IFU | `REV-D` | CURRENT | `ART-SYN-0301` rev D | `LCS-CF3018@B` | LE-011, 012, 014, 015 |
| `LBL-IFU-002` | IFU | `REV-A` | CURRENT | `ART-SYN-0302` rev A | `LCS-CF3018@B` | LE-011, 012, 014, 015 |
| `LBL-IFU-003` | IFU | `REV-B` | CURRENT | `ART-SYN-0303` rev B | `LCS-CF3018@B` | LE-011, 012, 014, 015 |

`LBL-CARTON-001/REV-B` shows that history is preserved. It is never traversed
for impact because only `CURRENT` revisions are.

### Configurations

| Config | Market | Language | Packaging | Label revision |
|---|---|---|---|---|
| `CFG-001` | MKT-EU | LANG-en | PKG-CARTON | `LBL-CARTON-001/REV-C` |
| `CFG-002` | MKT-EU | LANG-de | PKG-CARTON | `LBL-CARTON-001/REV-C` |
| `CFG-003` | MKT-US | LANG-en | PKG-CARTON | `LBL-CARTON-002/REV-B` |
| `CFG-004` | MKT-EU | LANG-en | PKG-POUCH | `LBL-POUCH-001/REV-B` |
| `CFG-005` | MKT-US | LANG-en | PKG-POUCH | `LBL-POUCH-001/REV-B` |
| `CFG-006` | MKT-EU | LANG-en | PKG-CARTON | `LBL-IFU-001/REV-D` |
| `CFG-007` | MKT-EU | LANG-de | PKG-CARTON | `LBL-IFU-001/REV-D` |
| `CFG-008` | MKT-EU | **LANG-fr** | PKG-CARTON | `LBL-IFU-002/REV-A` |
| `CFG-009` | MKT-US | LANG-en | PKG-CARTON | `LBL-IFU-003/REV-B` |

### Validation outcome for this document set (independent of any ECO)

| Rule | Result |
|---|---|
| V-13 | **GAP**: `CFG-008` uses (`MKT-EU`, `LANG-fr`), which is not in the RTM `market_language_scope` for `MKT-EU`. Gap ID `GAP:V-13:LCM-CF3018@A#CFG-008` |
| V-12 | Pass: every element LE-010 to LE-015 is in at least one `CURRENT` revision |
| V-14 | Pass |
| LCM-08 | INFO: translatable elements in `CFG-002`, `CFG-007` (`LANG-de`) and `CFG-008` (`LANG-fr`) need translations |

### Illustrative YAML (shape only)

```yaml
doc_id: LCM-CF3018
doc_type: LABEL_CONFIG_MATRIX
title: CardioFlow Coronary Stent — Label Configuration Matrix
revision: A
status: RELEASED
effective_date: 2026-07-15
product_ref: CF-3018
owner_role: LABELING_LEAD
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - approval_id: APR-SYN-0001
    role: LABELING_LEAD
    approver_id: USR-SYN-03
    date: 2026-07-12
  - approval_id: APR-SYN-0002
    role: QUALITY
    approver_id: USR-SYN-02
    date: 2026-07-13
change_history:
  - revision: A
    date: 2026-07-15
    summary: Initial release

sources:
  product_spec: PS-CF3018@B
  label_content: LCS-CF3018@B
  traceability: RTM-CF3018@A
  reference_data: REF-LABELOPS@A

labels:
  - label_id: LBL-IFU-002
    name: IFU, French
    document_kind: IFU
    status: ACTIVE
  # ... remaining labels

label_revisions:
  - label_id: LBL-IFU-002
    revision_id: REV-A
    status: CURRENT
    artwork_id: ART-SYN-0302
    artwork_revision: A
    renders_content_of: LCS-CF3018@B
    effective_date: 2026-07-15
    elements:
      - LCS-CF3018@B#LE-011
      - LCS-CF3018@B#LE-012
      - LCS-CF3018@B#LE-014
      - LCS-CF3018@B#LE-015
  # ... remaining revisions

configurations:
  - config_id: CFG-008
    variant: VAR-CF3018-3.0x18
    market: MKT-EU
    language: LANG-fr
    packaging: PKG-CARTON
    label_revision: LBL-IFU-002/REV-A
    status: ACTIVE
  # ... CFG-001 to CFG-009 as in the table above
```

## 6. Expected impact of ECO-1042 (test oracle)

This consolidates all six documents into the result the future Impact Engine
should produce for ECO-1042 (`PARAM-STERIL-METHOD`: `EO` → `RADIATION`, scope
resolved to `VAR-CF3018-3.0x18`). The engine's automated tests will be written
against it.

The classification rules will be specified in `docs/impact-engine/` (open item
O-4). The rules assumed here are:

- `VERIFIED` `CONDITIONAL` or `DIRECT_VALUE` link → `MUST_CHANGE`.
- An `UNVERIFIED` link, or a `VERIFIED` `INDIRECT` link → `REVIEW_REQUIRED` (D10).
- A validation `GAP` whose subject is in impact scope → `UNMAPPED_GAP`.
- All other gaps are listed in the run's validation section.

If the final rules change this outcome, this section must be updated
deliberately, not silently.

### 6.1 Manifest

`ECO-1042@A`, `PS-CF3018@B`, `LCS-CF3018@B`, `RTM-CF3018@A`, `LCM-CF3018@A`,
`REF-LABELOPS@A`, each with its content hash; ruleset `SRC-RULES 1.0.0`;
graph version recorded by the loader (ADR-0001).

### 6.2 Evidence path (example)

```
ECO-1042@A#CHG-01
  → PROPOSES_CHANGE_TO  PS-CF3018@B#PARAM-STERIL-METHOD
  ← DERIVED_FROM        LCS-CF3018@B#LE-011/DF-01          (VERIFIED, CONDITIONAL)
  ← CONTAINS            LCM-CF3018@A#LBL-IFU-001/REV-D     (CURRENT; ART-SYN-0301 rev D)
  ← USES_REVISION       LCM-CF3018@A#CFG-006, LCM-CF3018@A#CFG-007   (MKT-EU; LANG-en, LANG-de)
  ← SATISFIED_BY        RTM-CF3018@A#ROW-002               (REQ-SYN-001, MKT-EU, VERIFIED)
```

### 6.3 Findings

| Finding | Subject | Link | Label revisions | Configurations | Requirement (rows) | Markets | Languages |
|---|---|---|---|---|---|---|---|
| `MUST_CHANGE` | `LE-010` Sterilization symbol | `LE-010/DF-01` VERIFIED CONDITIONAL | `LBL-CARTON-001/REV-C`, `LBL-CARTON-002/REV-B`, `LBL-POUCH-001/REV-B` | CFG-001, 002, 003, 004, 005 | `REQ-SYN-001` (ROW-001, ROW-003) | MKT-EU, MKT-US | LANG-en, LANG-de |
| `MUST_CHANGE` | `LE-011` Sterilization statement | `LE-011/DF-01` VERIFIED CONDITIONAL | `LBL-CARTON-001/REV-C`, `LBL-CARTON-002/REV-B`, `LBL-IFU-001/REV-D`, `LBL-IFU-002/REV-A`, `LBL-IFU-003/REV-B` | CFG-001, 002, 003, 006, 007, 008, 009 | `REQ-SYN-001` (ROW-002, ROW-004) | MKT-EU, MKT-US | LANG-en, LANG-de, LANG-fr |
| `REVIEW_REQUIRED` | `LE-014` Storage statement | `LE-014/DF-02` UNVERIFIED INDIRECT (AI-suggested) | `LBL-CARTON-001/REV-C`, `LBL-CARTON-002/REV-B`, `LBL-IFU-001/REV-D`, `LBL-IFU-002/REV-A`, `LBL-IFU-003/REV-B` | CFG-001, 002, 003, 006, 007, 008, 009 | `REQ-SYN-004` potential scope (ROW-011, ROW-012) | MKT-EU, MKT-US | LANG-en, LANG-de, LANG-fr |
| `UNMAPPED_GAP` | `GAP:V-13:LCM-CF3018@A#CFG-008` | — | `LBL-IFU-002/REV-A` | CFG-008 | None traced for (`MKT-EU`, `LANG-fr`) | MKT-EU | LANG-fr |

The `UNMAPPED_GAP` is in scope because `CFG-008` uses a label revision that
contains `LE-011` (`MUST_CHANGE`) and `LE-014` (`REVIEW_REQUIRED`). It means a
traceability link is missing. It is **not** a compliance finding.

New content already defined by the LCS: `LE-010` → `SYM-SYN-STERILE-R`;
`LE-011` → "Sterilized using irradiation." Rendering and display wording belong
to Authoring.

### 6.4 Also reported (not findings)

| Item | Report entry |
|---|---|
| Excluded link | `LCS-CF3018@B#LE-015/DF-02`: REJECTED by `USR-SYN-06` (`REGULATORY_AFFAIRS_SPECIALIST`) on 2026-06-11, with rationale |
| Declared vs computed | Declared: `LE-010` only. Computed adds `LE-011` (`MUST_CHANGE`) and `LE-014` (`REVIEW_REQUIRED`) |
| Not affected | `LE-012`, `LE-013` (no link to the changed parameter) |
| Not traversed | `LBL-CARTON-001/REV-B` (`SUPERSEDED`) |
| Validation INFO | LCM-08 translation needs for CFG-002, CFG-007, CFG-008 |
| Requirement status | All requirements `SYNTHETIC_PLACEHOLDER` |
| Disclaimer | README §9, verbatim |

All six current label revisions contain at least one affected element. Each
needs human review and a human decision before any release. The engine only
reports. Authoring, Compliance, Translation, Artwork Verification and Workflow
act on the report, and humans authorize (ADR-0002).
