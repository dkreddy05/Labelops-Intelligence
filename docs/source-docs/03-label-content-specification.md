# 03 — Label Content Specification (LCS)

> **SYNTHETIC — NOT REAL DATA.** All label text, symbols and links below are
> illustrative prototypes. Symbol IDs are synthetic placeholders defined in
> [REF](06-reference-data.md), not references to any real symbol standard.

Shared conventions are defined in the [overview](README.md). This file adds
only what is specific to the Label Content Specification.

## 1. Purpose

The LCS is the **source of truth for what the label says, and why**. It lists
every label element (text, symbol or data field) and declares which PS
parameter each element is **derived from**.

`DERIVED_FROM` links connect a product change to the label. The Impact Engine
follows them from the changed parameter to the affected elements.

| Item | Value |
|---|---|
| Doc ID | `LCS-CF3018` |
| `doc_type` | `LABEL_CONTENT_SPEC` |
| Owner role | `LABELING_LEAD` |
| Approver roles | `LABELING_LEAD`, `REGULATORY_AFFAIRS_LEAD` |
| Master language | `LANG-en`. Translations belong to the Translation module |

Approving an LCS revision releases the document. It does **not** verify the
judgement-based links inside it (README §5.2).

## 2. Structure

```
LCS document
├── header                  (README §6)
├── product_spec            (document reference to the PS revision)
├── label_elements[]
│   └── derived_from[]      (one entry per DERIVED_FROM link, each with its own link_id)
└── non_label_parameters[]  (parameters assessed as not label-relevant)
```

### 2.1 `label_elements[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `element_id` | string | yes | `LE-NNN`, unique |
| `name` | string | yes | |
| `element_type` | enum | yes | `TEXT`, `SYMBOL`, `DATA_FIELD` |
| `master_text` | string | `TEXT` with a `DIRECT_VALUE` link | English master text; may contain `{PARAM-…}` placeholders |
| `data_source` | string | if `DATA_FIELD` | How the value is computed |
| `translatable` | boolean | yes | |
| `derived_from` | list | yes | May be empty only if the element uses no product data (V-09) |
| `no_requirement` | assessment block | no | Only if no RTM requirement applies (README §5.3, V-10) |

### 2.2 `derived_from[]`

Each entry is one `DERIVED_FROM` relationship with its own locator `LE-NNN/DF-NN`.

| Field | Type | Required | Rule |
|---|---|---|---|
| `link_id` | string | yes | `DF-NN`, unique within the element |
| `parameter` | item reference | yes | e.g. `PS-CF3018@B#PARAM-STERIL-METHOD` |
| `derivation_type` | enum | yes | See below |
| `value_map` | map | if `CONDITIONAL` | Parameter value → content (below) |
| `verification` | block | yes | README §5.2 |

| `derivation_type` | Meaning | Content definition |
|---|---|---|
| `DIRECT_VALUE` | The element shows the parameter value | `{PARAM-…}` placeholder in `master_text` |
| `CONDITIONAL` | The parameter value selects the content | `value_map`. `SYMBOL` elements map to REF symbol IDs. `TEXT` elements map to a text or to `OMIT` (element not printed) |
| `INDIRECT` | The content may depend on the parameter, but not mechanically | None. A human judges the effect. A `VERIFIED` `INDIRECT` link yields `REVIEW_REQUIRED` (D10) |

For `SYMBOL` elements, each `value_map` entry is also a `USES_SYMBOL`
relationship with property `when_value`, evidenced by the same link locator.

### 2.3 `non_label_parameters[]`

| Field | Type | Required |
|---|---|---|
| `parameter` | item reference | yes |
| `assessment` | assessment block (README §5.3) | yes |

## 3. Relationships and evidence

| Relationship | Evidence reference example |
|---|---|
| `DERIVED_FROM` (Element → Parameter) | `LCS-CF3018@B#LE-014/DF-02` |
| `USES_SYMBOL` (Element → Symbol, `when_value`) | `LCS-CF3018@B#LE-010/DF-01` |

Because every link has its own locator, a verification decision in PostgreSQL
(ADR-0002) always refers to exactly one link, e.g. `LCS-CF3018@B#LE-015/DF-02`.

## 4. LCS-specific validation rules

These add to README §7.3.

| Rule | Check | Severity |
|---|---|---|
| LCS-01 | `product_spec` is the PS revision in the manifest, with the same `product_ref` (V-16) | ERROR |
| LCS-02 | `element_id` unique; `link_id` unique within its element | ERROR |
| LCS-03 | Type-specific content present: `TEXT` has `master_text` or a `CONDITIONAL` `value_map`; `SYMBOL` has a `CONDITIONAL` link whose `value_map` targets REF symbols; `DATA_FIELD` has `data_source` | ERROR |
| LCS-04 | Every `{PARAM-…}` placeholder in `master_text` has a matching `DIRECT_VALUE` link | ERROR |
| LCS-05 | A `CONDITIONAL` `value_map` covers every `allowed_values` entry (`ENUM`) or both `true` and `false` (`BOOLEAN`) | GAP |
| LCS-06 | No parameter is both covered by a non-`REJECTED` link and listed in `non_label_parameters` | ERROR |
| LCS-07 | `value_map` symbol IDs resolve in REF (V-17) | ERROR |

LCS-05 matters for ECO-1042. If a map had no entry for `RADIATION`, the new
content would be undefined. That must surface as a gap before any artwork work starts.

## 5. Demo content: LCS-CF3018, revision B

Based on `PS-CF3018@B`. All text is synthetic. Final display wording is owned by Authoring.

| Element | Type | Link | Parameter | Derivation | Content | Verification |
|---|---|---|---|---|---|---|
| `LE-010` Sterilization symbol | SYMBOL | `DF-01` | `PARAM-STERIL-METHOD` | CONDITIONAL | `EO → SYM-SYN-STERILE-EO`, `RADIATION → SYM-SYN-STERILE-R` | VERIFIED (HUMAN) |
| `LE-011` Sterilization statement | TEXT | `DF-01` | `PARAM-STERIL-METHOD` | CONDITIONAL | `EO → "Sterilized using ethylene oxide."`, `RADIATION → "Sterilized using irradiation."` | VERIFIED (HUMAN) |
| `LE-012` Single-use statement | TEXT | `DF-01` | `PARAM-SINGLE-USE` | CONDITIONAL | `true → "For single use only."`, `false → OMIT` | VERIFIED (HUMAN) |
| `LE-013` Expiry date | DATA_FIELD | `DF-01` | `PARAM-SHELF-LIFE` | DIRECT_VALUE | `data_source`: manufacture date (lot record, outside the source documents) + shelf life | VERIFIED (HUMAN) |
| `LE-014` Storage statement (cartons and IFUs) | TEXT | `DF-01` | `PARAM-STORAGE-COND` | DIRECT_VALUE | `"{PARAM-STORAGE-COND}."` | VERIFIED (HUMAN) |
| | | `DF-02` | `PARAM-STERIL-METHOD` | INDIRECT | — | **UNVERIFIED** (AI_SUGGESTED) |
| `LE-015` "Do not resterilize" statement | TEXT | `DF-01` | `PARAM-SINGLE-USE` | CONDITIONAL | `true → "Do not resterilize."`, `false → OMIT` | VERIFIED (HUMAN) |
| | | `DF-02` | `PARAM-STERIL-METHOD` | INDIRECT | — | **REJECTED** (AI_SUGGESTED; "Statement follows from single use, not from the method.") |

Verified links were reviewed by `USR-SYN-05` (`LABELING_SPECIALIST`) on 2026-06-10.
The rejection of `LE-015/DF-02` was made by `USR-SYN-06`
(`REGULATORY_AFFAIRS_SPECIALIST`) on 2026-06-11.

`non_label_parameters`: `PARAM-STENT-MATERIAL`. Rationale: "Not shown on labels
in this synthetic demo". Assessed by `USR-SYN-05` (`LABELING_SPECIALIST`) on 2026-06-10.

V-15 coverage (README §5.4: at least one non-`REJECTED` link):

| Parameter | Covered by | Not counted |
|---|---|---|
| `PARAM-STERIL-METHOD` | `LE-010/DF-01`, `LE-011/DF-01` (VERIFIED), `LE-014/DF-02` (UNVERIFIED) | `LE-015/DF-02` (REJECTED) |
| `PARAM-SINGLE-USE` | `LE-012/DF-01`, `LE-015/DF-01` | — |
| `PARAM-SHELF-LIFE` | `LE-013/DF-01` | — |
| `PARAM-STORAGE-COND` | `LE-014/DF-01` | — |
| `PARAM-STENT-MATERIAL` | `non_label_parameters` | — |

### Illustrative YAML (shape only)

```yaml
doc_id: LCS-CF3018
doc_type: LABEL_CONTENT_SPEC
title: CardioFlow Coronary Stent — Label Content Specification
revision: B
status: RELEASED
effective_date: 2026-06-15
supersedes: LCS-CF3018@A
product_ref: CF-3018
owner_role: LABELING_LEAD
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - approval_id: APR-SYN-0001
    role: LABELING_LEAD
    approver_id: USR-SYN-03
    date: 2026-06-12
  - approval_id: APR-SYN-0002
    role: REGULATORY_AFFAIRS_LEAD
    approver_id: USR-SYN-04
    date: 2026-06-13
change_history:
  - revision: A
    date: 2026-02-01
    summary: Initial release
  - revision: B
    date: 2026-06-15
    summary: Aligned with PS-CF3018 revision B (storage statement)

product_spec: PS-CF3018@B

label_elements:
  - element_id: LE-010
    name: Sterilization symbol
    element_type: SYMBOL
    translatable: false
    derived_from:
      - link_id: DF-01
        parameter: PS-CF3018@B#PARAM-STERIL-METHOD
        derivation_type: CONDITIONAL
        value_map:
          EO: SYM-SYN-STERILE-EO
          RADIATION: SYM-SYN-STERILE-R
        verification:
          status: VERIFIED
          origin: HUMAN
          reviewer_role: LABELING_SPECIALIST
          reviewer_id: USR-SYN-05
          reviewed_on: 2026-06-10

  - element_id: LE-014
    name: Storage statement
    element_type: TEXT
    master_text: "{PARAM-STORAGE-COND}."
    translatable: true
    derived_from:
      - link_id: DF-01
        parameter: PS-CF3018@B#PARAM-STORAGE-COND
        derivation_type: DIRECT_VALUE
        verification:
          status: VERIFIED
          origin: HUMAN
          reviewer_role: LABELING_SPECIALIST
          reviewer_id: USR-SYN-05
          reviewed_on: 2026-06-10
      - link_id: DF-02
        parameter: PS-CF3018@B#PARAM-STERIL-METHOD
        derivation_type: INDIRECT
        verification:
          status: UNVERIFIED
          origin: AI_SUGGESTED
          suggested_by: "AI-ASSIST-SYN 0.0 (synthetic placeholder)"
          suggested_on: 2026-06-08

  - element_id: LE-015
    name: Do not resterilize statement
    element_type: TEXT
    translatable: true
    derived_from:
      - link_id: DF-01
        parameter: PS-CF3018@B#PARAM-SINGLE-USE
        derivation_type: CONDITIONAL
        value_map:
          true: "Do not resterilize."
          false: OMIT
        verification:
          status: VERIFIED
          origin: HUMAN
          reviewer_role: LABELING_SPECIALIST
          reviewer_id: USR-SYN-05
          reviewed_on: 2026-06-10
      - link_id: DF-02
        parameter: PS-CF3018@B#PARAM-STERIL-METHOD
        derivation_type: INDIRECT
        verification:
          status: REJECTED
          origin: AI_SUGGESTED
          suggested_by: "AI-ASSIST-SYN 0.0 (synthetic placeholder)"
          suggested_on: 2026-06-08
          reviewer_role: REGULATORY_AFFAIRS_SPECIALIST
          reviewer_id: USR-SYN-06
          reviewed_on: 2026-06-11
          rationale: "Statement follows from single use, not from the method."
  # ... LE-011, LE-012, LE-013 as in the table above

non_label_parameters:
  - parameter: PS-CF3018@B#PARAM-STENT-MATERIAL
    assessment:
      rationale: "Not shown on labels in this synthetic demo"
      assessed_by_role: LABELING_SPECIALIST
      assessed_by_id: USR-SYN-05
      assessed_on: 2026-06-10
```

## 6. What this means for ECO-1042

Following `DERIVED_FROM` links back from `PARAM-STERIL-METHOD`:

| Link | Status | Derivation | Expected treatment |
|---|---|---|---|
| `LE-010/DF-01` | VERIFIED | CONDITIONAL | In scope, `MUST_CHANGE`. New content: `SYM-SYN-STERILE-R` |
| `LE-011/DF-01` | VERIFIED | CONDITIONAL | In scope, `MUST_CHANGE`. New content: "Sterilized using irradiation." |
| `LE-014/DF-02` | UNVERIFIED | INDIRECT | In scope, `REVIEW_REQUIRED`. A human must confirm or reject the link |
| `LE-015/DF-02` | REJECTED | INDIRECT | Not in scope; listed as an excluded link |
| `LE-012`, `LE-013` | — | — | No link to this parameter; not affected |

The new content is already defined for both changed elements, so LCS-05 passes.
