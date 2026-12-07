# 01 — Product Specification (PS)

> **SYNTHETIC — NOT REAL DATA.** CardioFlow Coronary Stent and all values below
> are illustrative prototypes. They describe no real product or manufacturer.

Shared conventions (IDs, evidence references, header, manifest, cross-document
rules) are defined in the [overview](README.md). This file adds only what is
specific to the Product Specification.

## 1. Purpose

The PS is the **source of truth for what the product is**: the product, its
variants, its parameters, and the value of each parameter for each variant.

Other documents only *refer* to PS values; they never restate them:

- The **ECO** names a parameter, the variants in scope and the current and proposed values.
- The **LCS** links label elements to parameters (`DERIVED_FROM`).
- The **LCM** links label configurations to variants (`CONFIGURES`).

| Item | Value |
|---|---|
| Doc ID | `PS-CF3018` |
| `doc_type` | `PRODUCT_SPEC` |
| Owner role | `ENGINEERING_LEAD` |
| Approver roles | `ENGINEERING_LEAD`, `QUALITY` |
| File | `PS-CF3018@<revision>.yaml`, one file per revision (ADR-0001) |

## 2. Structure

```
PS document
├── header              (README §6)
├── product
├── variants[]
└── parameters[]        (definition of each parameter)
    └── values[]        (one value per variant, decision D13)
```

### 2.1 `product`

| Field | Type | Required | Rule |
|---|---|---|---|
| `product_ref` | string | yes | Must equal header `product_ref` (`CF-3018`) |
| `name` | string | yes | `CardioFlow Coronary Stent` |
| `description` | string | no | Plain-language description |

The header `product_ref` is authoritative. `product.product_ref` is kept only so
that the `product` block is self-describing; PS-01 checks the two are equal.

### 2.2 `variants[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `variant_id` | string | yes | README §4.3; must match `diameter_mm` and `length_mm` |
| `diameter_mm` | decimal | yes | > 0, one decimal place |
| `length_mm` | integer | yes | > 0 |
| `status` | enum | yes | `ACTIVE`, `INACTIVE` |
| `external_refs` | list | no | `{source_system, source_record_id}` (README §4.2) |

Diameter and length define the variant, so they are attributes, not parameters.

### 2.3 `parameters[]`

| Field | Type | Required | Rule |
|---|---|---|---|
| `param_id` | string | yes | README §4.3, unique in the document |
| `name` | string | yes | |
| `category` | enum | yes | `STERILIZATION`, `MATERIAL`, `STORAGE`, `SHELF_LIFE`, `USAGE`, `OTHER` |
| `data_type` | enum | yes | `ENUM`, `NUMBER`, `TEXT`, `BOOLEAN` |
| `allowed_values` | list | if `ENUM` | Codes, e.g. `[EO, RADIATION]` |
| `unit` | string | if `NUMBER` | e.g. `months` |
| `external_refs` | list | no | Design record behind the parameter, e.g. `{source_system: DHF-SYN, source_record_id: DHF-SYN-0007}` |
| `values` | list | yes | See §2.4 |

### 2.4 `parameters[].values[]`

Each entry is one `HAS_PARAMETER` relationship (variant → parameter) with its value.

| Field | Type | Required | Rule |
|---|---|---|---|
| `value_id` | string | yes | `VAL-NN`, unique within the parameter |
| `variant` | string | yes | A `variant_id` in this document |
| `value` | any | yes | Must match `data_type`; `ENUM` values must be in `allowed_values` |

There is no `ALL` shortcut in the PS. Every variant gets an explicit value, so a
variant added in a later revision can never silently inherit a value.

The PS has **no "label-relevant" flag**. Whether a parameter affects the label
is declared only in the LCS (`DERIVED_FROM`, or `non_label_parameters`; README V-15).

## 3. Relationships and evidence

| Relationship | Evidence reference example |
|---|---|
| `HAS_VARIANT` (Product → Variant) | `PS-CF3018@B#VAR-CF3018-3.0x18` |
| `HAS_PARAMETER` (Variant → Parameter, with `value`) | `PS-CF3018@B#PARAM-STERIL-METHOD/VAL-01` |

Both are structural links in a released, approved document. They need no
verification block (README §5.2).

## 4. PS-specific validation rules

These add to the cross-document rules in README §7.3.

| Rule | Check | Severity |
|---|---|---|
| PS-01 | `product.product_ref` equals header `product_ref` | ERROR |
| PS-02 | `variant_id` unique and consistent with `diameter_mm` / `length_mm` | ERROR |
| PS-03 | `param_id` unique in the document; `value_id` unique within its parameter | ERROR |
| PS-04 | Every `value` matches `data_type`; `ENUM` values are in `allowed_values` | ERROR |
| PS-05 | `NUMBER` parameters have a `unit` | ERROR |
| PS-06 | Every `values[].variant` exists in `variants[]` | ERROR |
| PS-07 | Exactly one value per (parameter, `ACTIVE` variant) | ERROR |
| PS-08 | At least one `ACTIVE` variant | ERROR |

## 5. Demo content: PS-CF3018, revision B

Revision B is the released baseline that ECO-1042 proposes to change. All
values are synthetic. There is one variant, `VAR-CF3018-3.0x18` (`ACTIVE`,
external ref `ERP-SYN` / `ITEM-SYN-30018`), so every parameter has one value, `VAL-01`.

| Parameter | Category | Type | `VAL-01` (VAR-CF3018-3.0x18) |
|---|---|---|---|
| `PARAM-STERIL-METHOD` | STERILIZATION | ENUM `[EO, RADIATION]` | `EO` |
| `PARAM-SINGLE-USE` | USAGE | BOOLEAN | `true` |
| `PARAM-SHELF-LIFE` | SHELF_LIFE | NUMBER (months) | `24` |
| `PARAM-STORAGE-COND` | STORAGE | TEXT | `Store in a cool, dry place` |
| `PARAM-STENT-MATERIAL` | MATERIAL | TEXT | `Cobalt-chromium alloy (synthetic)` |

Roles in the demo:

- `PARAM-STERIL-METHOD` is what ECO-1042 proposes to change.
- `PARAM-STORAGE-COND` feeds the storage statement `LE-014`. That element also
  has an unverified link to the sterilization method, which produces the
  `REVIEW_REQUIRED` case.
- `PARAM-STENT-MATERIAL` is listed in the LCS as not label-relevant, so V-15 is
  satisfied explicitly rather than by omission.

### Illustrative YAML (shape only)

```yaml
doc_id: PS-CF3018
doc_type: PRODUCT_SPEC
title: CardioFlow Coronary Stent — Product Specification
revision: B
status: RELEASED
effective_date: 2026-06-01
supersedes: PS-CF3018@A
product_ref: CF-3018
owner_role: ENGINEERING_LEAD
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - approval_id: APR-SYN-0001
    role: ENGINEERING_LEAD
    approver_id: USR-SYN-01
    date: 2026-05-28
  - approval_id: APR-SYN-0002
    role: QUALITY
    approver_id: USR-SYN-02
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
    external_refs:
      - source_system: ERP-SYN
        source_record_id: ITEM-SYN-30018

parameters:
  - param_id: PARAM-STERIL-METHOD
    name: Sterilization method
    category: STERILIZATION
    data_type: ENUM
    allowed_values: [EO, RADIATION]
    external_refs:
      - source_system: DHF-SYN
        source_record_id: DHF-SYN-0007
    values:
      - value_id: VAL-01
        variant: VAR-CF3018-3.0x18
        value: EO
  - param_id: PARAM-SHELF-LIFE
    name: Shelf life
    category: SHELF_LIFE
    data_type: NUMBER
    unit: months
    values:
      - value_id: VAL-01
        variant: VAR-CF3018-3.0x18
        value: 24
  # ... remaining parameters as in the table above
```

## 6. How ECO-1042 uses this document

1. ECO-1042 change line `CHG-01` references `PS-CF3018@B#PARAM-STERIL-METHOD`
   with `variant_scope: ALL_ACTIVE`.
2. At load time, `ALL_ACTIVE` is expanded against PS revision B to
   `[VAR-CF3018-3.0x18]`. The expanded list is recorded in the impact run (D13).
3. V-06 checks that `old_value: EO` equals `VAL-01` for that variant. PS-04 checks
   that `new_value: RADIATION` is in `allowed_values`.
4. Revision B is never edited. If humans approve and implement the change
   (ADR-0002), revision C is released with `value: RADIATION` and
   `change_history.eco_ref: ECO-1042@A`. Revision B becomes `SUPERSEDED`. Old
   manifests that pin revision B stay valid (ADR-0001).

## 7. Open points

- O-2: whether `allowed_values` should move to a central controlled vocabulary.
