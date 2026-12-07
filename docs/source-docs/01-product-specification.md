# 01 — Product Specification (PS)

> **SYNTHETIC — NOT REAL DATA.** CardioFlow Coronary Stent and all values below
> are illustrative prototypes. They describe no real product or manufacturer.

Shared conventions (IDs, evidence references, header block, cross-document
rules) are defined in the [overview](README.md). This file only adds what is
specific to the Product Specification.

## 1. Purpose

The Product Specification is the **source of truth for what the product is**:
its variants and its technical parameters. It answers questions like "What is
the sterilization method of CF-3018 in revision B?"

Other documents only *refer* to PS values; they never restate them:

- The **ECO** names a PS parameter and its current (`old_value`) and proposed (`new_value`) values.
- The **LCS** links label elements to PS parameters (`DERIVED_FROM`).
- The **LCM** links label items to PS variants (`FOR_VARIANT`).

| Item | Value |
|---|---|
| Doc ID | `PS-CF3018` |
| `doc_type` | `PRODUCT_SPEC` |
| Owner (role) | R&D / Engineering |
| Approvers (roles) | Engineering lead, Quality |
| File (later) | `data/source-docs/PS-CF3018.yaml` (location to be confirmed when data files are created) |

## 2. Structure

```
PS document
├── header            (common header, see README §6)
├── product           (one product)
├── variants[]        (one or more physical variants)
└── parameters[]      (technical parameters, each scoped to variants)
```

### 2.1 `product`

| Field | Type | Required | Rule |
|---|---|---|---|
| `product_ref` | string | yes | Must equal header `product_ref` (`CF-3018`) |
| `name` | string | yes | `CardioFlow Coronary Stent` |
| `description` | string | no | Short plain-language description |

### 2.2 `variants[]`

A variant is one physical, orderable configuration.

| Field | Type | Required | Rule |
|---|---|---|---|
| `variant_id` | string | yes | Pattern `VAR-<product>-<diameter>x<length>` |
| `diameter_mm` | decimal | yes | > 0, one decimal place |
| `length_mm` | integer | yes | > 0 |
| `status` | enum | yes | `ACTIVE`, `DISCONTINUED` |

Diameter and length are **variant attributes**, not parameters, because they
*define* the variant. The `variant_id` must match them: `VAR-CF3018-3.0x18`
requires `diameter_mm: 3.0` and `length_mm: 18`.

### 2.3 `parameters[]`

A parameter is a technical property that can be changed through an ECO.

| Field | Type | Required | Rule |
|---|---|---|---|
| `param_id` | string | yes | Pattern `PARAM-<NAME>`, unique in the document |
| `name` | string | yes | Human-readable name |
| `category` | enum | yes | `STERILIZATION`, `MATERIAL`, `STORAGE`, `SHELF_LIFE`, `USAGE`, `OTHER` |
| `data_type` | enum | yes | `ENUM`, `NUMBER`, `TEXT`, `BOOLEAN` |
| `allowed_values` | list | if `ENUM` | Codes, e.g. `[EO, RADIATION]` |
| `unit` | string | if `NUMBER` | e.g. `months`, `°C` |
| `value` | any | yes | Must match `data_type`; an `ENUM` value must be in `allowed_values` |
| `applies_to` | list | yes | `variant_id`s, or `[ALL]` |
| `source_record` | string | no | Free-text pointer to the (synthetic) design record behind the value |

The PS deliberately has **no "label-relevant" flag**. Whether a parameter
affects the label is declared by the LCS (`DERIVED_FROM`, or explicitly "not
label-relevant"; see README V-15). This keeps the decision in one place and
prevents the PS from silently hiding a parameter.

## 3. Evidence references produced by the PS

The PS is referenced, never referencing. Other documents point into it:

| Target | Evidence reference example |
|---|---|
| A parameter | `PS-CF3018@B#PARAM-STERIL-METHOD` |
| A variant | `PS-CF3018@B#VAR-CF3018-3.0x18` |

The `BELONGS_TO` (parameter → variant) relationship comes from the
parameter's `applies_to` field. Its evidence is the parameter entry itself.
These links have status `VERIFIED` by virtue of the released, approved PS
revision.

## 4. PS-specific validation rules

These rules add to the cross-document rules V-01 to V-15 in the README.

| Rule | Check | Severity |
|---|---|---|
| PS-01 | `product.product_ref` equals header `product_ref` | ERROR |
| PS-02 | `variant_id` is unique and consistent with `diameter_mm` / `length_mm` | ERROR |
| PS-03 | `param_id` is unique in the document | ERROR |
| PS-04 | `value` matches `data_type`; `ENUM` values are in `allowed_values` | ERROR |
| PS-05 | `NUMBER` parameters have a `unit` | ERROR |
| PS-06 | `applies_to` contains only existing `variant_id`s, or exactly `[ALL]` | ERROR |
| PS-07 | At most one `RELEASED` revision of `PS-CF3018` at a time; older ones are `SUPERSEDED` | ERROR |
| PS-08 | At least one `ACTIVE` variant | ERROR |

## 5. Demo content (CF-3018, revision B)

Revision B is the current released baseline that ECO-1042 will change.
All values are synthetic.

| Parameter | Category | Type | Value | Applies to |
|---|---|---|---|---|
| `PARAM-STERIL-METHOD` | STERILIZATION | ENUM `[EO, RADIATION]` | `EO` | ALL |
| `PARAM-SINGLE-USE` | USAGE | BOOLEAN | `true` | ALL |
| `PARAM-SHELF-LIFE` | SHELF_LIFE | NUMBER (months) | `24` | ALL |
| `PARAM-STORAGE-COND` | STORAGE | TEXT | `Store in a cool, dry place` | ALL |
| `PARAM-STENT-MATERIAL` | MATERIAL | TEXT | `Cobalt-chromium alloy (synthetic)` | ALL |

Design notes for the demo:

- **`PARAM-STERIL-METHOD`** is the parameter that ECO-1042 changes (`EO` → `RADIATION`).
- **`PARAM-STORAGE-COND`** is the planned `REVIEW_REQUIRED` case. The LCS will
  link its IFU storage statement to the sterilization parameter only with an
  `UNVERIFIED` link (README §8).
- **`PARAM-STENT-MATERIAL`** will be listed in the LCS as "not label-relevant"
  for this demo. This shows the V-15 rule being satisfied explicitly instead of
  by omission.

### Illustrative YAML (shape only; the real data file comes later)

```yaml
doc_id: PS-CF3018
doc_type: PRODUCT_SPEC
title: CardioFlow Coronary Stent — Product Specification
revision: B
status: RELEASED
effective_date: 2026-06-01
supersedes: A
product_ref: CF-3018
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - role: Engineering Lead
    name: "Synthetic Approver 1"
    date: 2026-05-28
  - role: Quality
    name: "Synthetic Approver 2"
    date: 2026-05-29
change_history:
  - revision: A
    date: 2026-01-15
    summary: Initial release
  - revision: B
    date: 2026-06-01
    summary: Added storage condition parameter

product:
  product_ref: CF-3018
  name: CardioFlow Coronary Stent

variants:
  - variant_id: VAR-CF3018-3.0x18
    diameter_mm: 3.0
    length_mm: 18
    status: ACTIVE

parameters:
  - param_id: PARAM-STERIL-METHOD
    name: Sterilization method
    category: STERILIZATION
    data_type: ENUM
    allowed_values: [EO, RADIATION]
    value: EO
    applies_to: [ALL]
    source_record: "DHF-SYN-0007 (synthetic design record)"
  - param_id: PARAM-SHELF-LIFE
    name: Shelf life
    category: SHELF_LIFE
    data_type: NUMBER
    unit: months
    value: 24
    applies_to: [ALL]
  # ... remaining parameters as in the table above
```

## 6. How ECO-1042 uses this document

1. ECO-1042 references `PS-CF3018@B#PARAM-STERIL-METHOD` with
   `old_value: EO`, `new_value: RADIATION`.
2. Rule V-06 checks that `old_value` (`EO`) equals the value in PS revision B.
   A mismatch rejects the ECO, because it would be changing something that is
   not the current baseline.
3. Rule PS-04 is also applied to `new_value`: `RADIATION` must be in
   `allowed_values`.
4. PS revision B stays unchanged. Once a human approves and implements the ECO,
   a new revision C is released with `value: RADIATION`. Revision B becomes
   `SUPERSEDED` but is never edited, so old impact runs stay reproducible.

## 7. Open points

- Whether `allowed_values` should be maintained centrally (a controlled vocabulary) rather than per document. Per document is enough for the demo.
