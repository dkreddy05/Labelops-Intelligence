# 03 — Label Content Specification (LCS)

> **SYNTHETIC — NOT REAL DATA.** All label text, symbols and links below are
> illustrative prototypes. Symbol IDs are synthetic placeholders, not
> references to any real symbol standard.

Shared conventions are defined in the [overview](README.md). This file only
adds what is specific to the Label Content Specification.

## 1. Purpose

The LCS is the **source of truth for what the label says, and why**. It lists
every label element (a piece of text, a symbol or a data field) and declares
which Product Specification parameter each element is **derived from**.

The `DERIVED_FROM` links in this document are the bridge between a product
change and the label. The Impact Engine will follow them from the changed
parameter to the affected elements.

| Item | Value |
|---|---|
| Doc ID | `LCS-CF3018` |
| `doc_type` | `LABEL_CONTENT_SPEC` |
| Owner (role) | Labeling |
| Approvers (roles) | Labeling lead, Regulatory Affairs |
| Master language | English (`LANG-en`). Translations are owned by the Translation module, not this document. |

## 2. Structure

```
LCS document
├── header                  (common header, see README §6)
├── product_spec            (the PS revision this LCS is based on)
├── label_elements[]        (text, symbols, data fields)
│   └── derived_from[]      (links to PS parameters, each with a verification block)
└── non_label_parameters[]  (PS parameters explicitly assessed as not label-relevant)
```

### 2.1 `product_spec`

| Field | Type | Required | Rule |
|---|---|---|---|
| `product_spec` | evidence ref | yes | A `RELEASED` PS revision, e.g. `PS-CF3018@B` |

### 2.2 `label_elements[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `element_id` | string | yes | `LE-<NNN>`, unique |
| `name` | string | yes | Human-readable name |
| `element_type` | enum | yes | `TEXT`, `SYMBOL`, `DATA_FIELD` |
| `master_text` | string | if `TEXT` | English master text. May contain `{PARAM-...}` placeholders. |
| `value_map` | map | if `SYMBOL` | Parameter value → synthetic symbol ID, e.g. `EO: SYM-SYN-STERILE-EO` |
| `data_source` | string | if `DATA_FIELD` | How the value is computed, e.g. `"manufacture date + PARAM-SHELF-LIFE"` |
| `translatable` | boolean | yes | `true` for text that needs translation |
| `derived_from` | list | yes | May be empty only if the element uses no product data (V-09) |
| `no_requirement` | object | no | `{rationale, assessed_by_role, assessed_on}`. Only if no RTM requirement applies (V-10). |

### 2.3 `derived_from[]`

Each entry is one `DERIVED_FROM` relationship.

| Field | Type | Required | Rule |
|---|---|---|---|
| `parameter` | evidence ref | yes | A PS parameter, e.g. `PS-CF3018@B#PARAM-STERIL-METHOD` |
| `derivation_type` | enum | yes | See below |
| `verification` | block | yes | Shared verification block (README §5) |

| `derivation_type` | Meaning | Example |
|---|---|---|
| `DIRECT_VALUE` | The element displays the parameter value | "Sterilized using {PARAM-STERIL-METHOD}" |
| `CONDITIONAL` | The parameter value selects the content | Symbol chosen through `value_map` |
| `INDIRECT` | The content may depend on the parameter, but not mechanically | Storage guidance that might change with the sterilization process |

### 2.4 `non_label_parameters[]`

This is how rule V-15 is met explicitly. Every PS parameter must appear either
in some element's `derived_from` or here.

| Field | Type | Required |
|---|---|---|
| `parameter` | evidence ref | yes |
| `rationale` | string | yes |
| `assessed_by_role` | string | yes |
| `assessed_on` | date | yes |

## 3. Evidence references produced by the LCS

| Target | Example |
|---|---|
| A label element | `LCS-CF3018@B#LE-011` |
| A `DERIVED_FROM` link | The element entry that declares it, e.g. `LCS-CF3018@B#LE-011` |

## 4. LCS-specific validation rules

These rules add to the cross-document rules V-01 to V-15 in the README.

| Rule | Check | Severity |
|---|---|---|
| LCS-01 | `product_spec` resolves to a `RELEASED` PS revision with the same `product_ref` | ERROR |
| LCS-02 | `element_id`s unique | ERROR |
| LCS-03 | Type-specific fields present (`master_text` / `value_map` / `data_source`) | ERROR |
| LCS-04 | Every `{PARAM-...}` placeholder in `master_text` also appears in `derived_from` | ERROR |
| LCS-05 | A `SYMBOL` `value_map` covers every `allowed_values` entry of its `CONDITIONAL` parameter | GAP |
| LCS-06 | No parameter appears both in `derived_from` (non-`REJECTED`) and in `non_label_parameters` | ERROR |
| LCS-07 | `origin: AI_SUGGESTED` links are not `VERIFIED` without a human `reviewer_role` (V-08) | ERROR |
| LCS-08 | An element whose only links are `REJECTED` and which has no other product source is reported for review | GAP |

LCS-05 matters for ECO-1042: if the symbol map had no entry for `RADIATION`,
there would be no defined new content for the change. That must be visible
as a gap, not discovered later on the artwork.

## 5. Demo content: LCS-CF3018, revision B

Based on `PS-CF3018@B`. All text is synthetic.

| Element | Type | Content (master) | `derived_from` | Verification |
|---|---|---|---|---|
| `LE-010` Sterilization symbol | SYMBOL | `EO → SYM-SYN-STERILE-EO`, `RADIATION → SYM-SYN-STERILE-R` | `PARAM-STERIL-METHOD` (CONDITIONAL) | VERIFIED |
| `LE-011` Sterilization statement | TEXT | "Sterilized using {PARAM-STERIL-METHOD}." | `PARAM-STERIL-METHOD` (DIRECT_VALUE) | VERIFIED |
| `LE-012` Single-use statement | TEXT | "For single use only." | `PARAM-SINGLE-USE` (CONDITIONAL) | VERIFIED |
| `LE-013` Expiry date | DATA_FIELD | manufacture date + shelf life | `PARAM-SHELF-LIFE` (DIRECT_VALUE) | VERIFIED |
| `LE-014` Storage statement | TEXT | "{PARAM-STORAGE-COND}." | `PARAM-STORAGE-COND` (DIRECT_VALUE) | VERIFIED |
| | | | `PARAM-STERIL-METHOD` (INDIRECT) | **UNVERIFIED** (origin `AI_SUGGESTED`) |
| `LE-015` "Do not resterilize" statement | TEXT | "Do not resterilize." | `PARAM-SINGLE-USE` (CONDITIONAL) | VERIFIED |
| | | | `PARAM-STERIL-METHOD` (INDIRECT) | **REJECTED**: "Statement follows from single use, not from the method." |

`non_label_parameters`: `PARAM-STENT-MATERIAL`, rationale "Not shown on
labels in this synthetic demo", assessed by Labeling Specialist.

V-15 coverage check: every PS revision B parameter is accounted for.

| Parameter | Accounted for by |
|---|---|
| `PARAM-STERIL-METHOD` | LE-010, LE-011 (and LE-014 unverified, LE-015 rejected) |
| `PARAM-SINGLE-USE` | LE-012, LE-015 |
| `PARAM-SHELF-LIFE` | LE-013 |
| `PARAM-STORAGE-COND` | LE-014 |
| `PARAM-STENT-MATERIAL` | `non_label_parameters` |

### Illustrative YAML (shape only)

```yaml
doc_id: LCS-CF3018
doc_type: LABEL_CONTENT_SPEC
title: CardioFlow Coronary Stent — Label Content Specification
revision: B
status: RELEASED
effective_date: 2026-06-15
supersedes: A
product_ref: CF-3018
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - role: Labeling Lead
    name: "Synthetic Approver 3"
    date: 2026-06-12
  - role: Regulatory Affairs
    name: "Synthetic Approver 4"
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
    value_map:
      EO: SYM-SYN-STERILE-EO
      RADIATION: SYM-SYN-STERILE-R
    translatable: false
    derived_from:
      - parameter: PS-CF3018@B#PARAM-STERIL-METHOD
        derivation_type: CONDITIONAL
        verification:
          status: VERIFIED
          reviewer_role: Labeling Specialist
          reviewed_on: 2026-06-10
          origin: HUMAN

  - element_id: LE-014
    name: Storage statement
    element_type: TEXT
    master_text: "{PARAM-STORAGE-COND}."
    translatable: true
    derived_from:
      - parameter: PS-CF3018@B#PARAM-STORAGE-COND
        derivation_type: DIRECT_VALUE
        verification:
          status: VERIFIED
          reviewer_role: Labeling Specialist
          reviewed_on: 2026-06-10
          origin: HUMAN
      - parameter: PS-CF3018@B#PARAM-STERIL-METHOD
        derivation_type: INDIRECT
        verification:
          status: UNVERIFIED
          origin: AI_SUGGESTED

  - element_id: LE-015
    name: Do not resterilize statement
    element_type: TEXT
    master_text: "Do not resterilize."
    translatable: true
    derived_from:
      - parameter: PS-CF3018@B#PARAM-SINGLE-USE
        derivation_type: CONDITIONAL
        verification:
          status: VERIFIED
          reviewer_role: Labeling Specialist
          reviewed_on: 2026-06-10
          origin: HUMAN
      - parameter: PS-CF3018@B#PARAM-STERIL-METHOD
        derivation_type: INDIRECT
        verification:
          status: REJECTED
          reviewer_role: Regulatory Affairs Specialist
          reviewed_on: 2026-06-11
          rationale: "Statement follows from single use, not from the method."
          origin: AI_SUGGESTED
  # ... LE-011, LE-012, LE-013 as in the table above

non_label_parameters:
  - parameter: PS-CF3018@B#PARAM-STENT-MATERIAL
    rationale: "Not shown on labels in this synthetic demo"
    assessed_by_role: Labeling Specialist
    assessed_on: 2026-06-10
```

## 6. What this means for ECO-1042

Following `DERIVED_FROM` links back from `PARAM-STERIL-METHOD`:

| Element | Link status | Expected treatment |
|---|---|---|
| LE-010, LE-011 | VERIFIED | In scope, candidate `MUST_CHANGE` |
| LE-014 | UNVERIFIED | In scope, `REVIEW_REQUIRED` (a human must confirm or reject the link) |
| LE-015 | REJECTED | Not in scope, listed as an excluded link in the report |
| LE-012, LE-013 | No link to this parameter | Not affected |

The new content is already defined for both changed elements:
- LE-010 maps `RADIATION` to `SYM-SYN-STERILE-R`.
- LE-011 renders as "Sterilized using RADIATION."

Display wording for the code (for example "radiation" rather than "RADIATION")
belongs to Authoring and is out of scope for this document.
