# 06 — Reference Data (REF)

> **SYNTHETIC — NOT REAL DATA.** Symbols, regulatory sources and users below are
> synthetic placeholders. Symbol IDs do not refer to any real symbol standard.
> Regulatory sources do not refer to any real regulation or standard. Users are
> invented and represent no real person.

Shared conventions are defined in the [overview](README.md). This document
implements decisions D3 and D4.

## 1. Purpose

REF is the **shared vocabulary** every other document uses: markets, languages,
packaging levels, symbols, regulatory sources, roles and users. Each list is
defined once, here, so that no document can invent its own codes.

| Item | Value |
|---|---|
| Doc ID | `REF-LABELOPS` |
| `doc_type` | `REFERENCE_DATA` |
| Owner role | `QUALITY` |
| Approver roles | `QUALITY`, `REGULATORY_AFFAIRS_LEAD` |
| `product_ref` | Not applicable (REF is product-independent) |

## 2. Structure

```
REF document
├── header                (common header, README §6; no product_ref)
├── markets[]
├── languages[]
├── packaging[]
├── symbols[]
├── regulatory_sources[]
├── roles[]
└── users[]
```

| List | Fields | Notes |
|---|---|---|
| `markets[]` | `market_id`, `name` | Internal codes, not ISO country codes. `MKT-EU` is a region |
| `languages[]` | `language_id`, `name` | ISO 639-1 language code with an optional ISO 3166 region (`LANG-de-AT`) |
| `packaging[]` | `packaging_id`, `name`, `description` | Packaging level a label is applied to or an IFU is placed in |
| `symbols[]` | `symbol_id`, `description`, `synthetic: true`, `confirmation_status` | `confirmation_status: TO_BE_CONFIRMED_BY_REGULATORY_AFFAIRS` for every demo symbol |
| `regulatory_sources[]` | `source_id`, `title`, `source_status`, `synthetic: true` | `source_status: SYNTHETIC_PLACEHOLDER`. No real source is named |
| `roles[]` | `role_id`, `name`, `human_only: true` | Every role is a human role. No role may be held by an AI component |
| `users[]` | `user_id`, `display_name`, `roles`, `synthetic: true` | Placeholder people for approvals and reviews |

## 3. Validation rules

| Rule | Check | Severity |
|---|---|---|
| REF-01 | IDs unique per list and match README §4.3 | ERROR |
| REF-02 | Every symbol, regulatory source and user has `synthetic: true` | ERROR |
| REF-03 | Every user's `roles` exist in `roles[]`; every role has `human_only: true` | ERROR |
| REF-04 | No `regulatory_sources` entry has a `source_status` other than `SYNTHETIC_PLACEHOLDER` unless a human `REGULATORY_AFFAIRS_LEAD` approval is recorded for that revision | ERROR |

## 4. Demo content: REF-LABELOPS, revision A

| List | Entries |
|---|---|
| Markets | `MKT-EU` European Union; `MKT-US` United States |
| Languages | `LANG-en` English; `LANG-de` German; `LANG-fr` French |
| Packaging | `PKG-POUCH` Pouch (inner package); `PKG-CARTON` Unit carton |
| Symbols | `SYM-SYN-STERILE-EO` "Synthetic placeholder: sterilized with ethylene oxide"; `SYM-SYN-STERILE-R` "Synthetic placeholder: sterilized by irradiation" |
| Regulatory sources | `SRC-SYN-001` "Synthetic labeling requirements catalogue (placeholder)" |

Roles:

| `role_id` | Name |
|---|---|
| `ENGINEERING_LEAD` | Engineering Lead |
| `QUALITY` | Quality |
| `LABELING_LEAD` | Labeling Lead |
| `LABELING_SPECIALIST` | Labeling Specialist |
| `REGULATORY_AFFAIRS_LEAD` | Regulatory Affairs Lead |
| `REGULATORY_AFFAIRS_SPECIALIST` | Regulatory Affairs Specialist |
| `MANUFACTURING_ENGINEER` | Manufacturing Engineer |
| `CCB_CHAIR` | Change Control Board Chair |
| `CCB_MEMBER` | Change Control Board Member |

Users (all synthetic):

| `user_id` | Display name | Roles |
|---|---|---|
| `USR-SYN-01` | Synthetic Person 01 | `ENGINEERING_LEAD`, `CCB_MEMBER` |
| `USR-SYN-02` | Synthetic Person 02 | `QUALITY`, `CCB_MEMBER` |
| `USR-SYN-03` | Synthetic Person 03 | `LABELING_LEAD`, `CCB_MEMBER` |
| `USR-SYN-04` | Synthetic Person 04 | `REGULATORY_AFFAIRS_LEAD`, `CCB_MEMBER` |
| `USR-SYN-05` | Synthetic Person 05 | `LABELING_SPECIALIST` |
| `USR-SYN-06` | Synthetic Person 06 | `REGULATORY_AFFAIRS_SPECIALIST` |
| `USR-SYN-07` | Synthetic Person 07 | `MANUFACTURING_ENGINEER` |
| `USR-SYN-08` | Synthetic Person 08 | `CCB_CHAIR` |

### Illustrative YAML (shape only)

```yaml
doc_id: REF-LABELOPS
doc_type: REFERENCE_DATA
title: LabelOps Reference Data
revision: A
status: RELEASED
effective_date: 2026-05-15
owner_role: QUALITY
synthetic: true
synthetic_notice: "SYNTHETIC — NOT REAL DATA"
approvals:
  - approval_id: APR-SYN-0001
    role: QUALITY
    approver_id: USR-SYN-02
    date: 2026-05-12
  - approval_id: APR-SYN-0002
    role: REGULATORY_AFFAIRS_LEAD
    approver_id: USR-SYN-04
    date: 2026-05-13
change_history:
  - revision: A
    date: 2026-05-15
    summary: Initial release

markets:
  - market_id: MKT-EU
    name: European Union
  - market_id: MKT-US
    name: United States

languages:
  - language_id: LANG-en
    name: English
  - language_id: LANG-de
    name: German
  - language_id: LANG-fr
    name: French

packaging:
  - packaging_id: PKG-POUCH
    name: Pouch
    description: Inner package holding the device
  - packaging_id: PKG-CARTON
    name: Unit carton
    description: Outer carton holding the pouch and the IFU

symbols:
  - symbol_id: SYM-SYN-STERILE-R
    description: "Synthetic placeholder: sterilized by irradiation"
    synthetic: true
    confirmation_status: TO_BE_CONFIRMED_BY_REGULATORY_AFFAIRS
  # ... SYM-SYN-STERILE-EO

regulatory_sources:
  - source_id: SRC-SYN-001
    title: Synthetic labeling requirements catalogue (placeholder)
    source_status: SYNTHETIC_PLACEHOLDER
    synthetic: true

roles:
  - role_id: LABELING_SPECIALIST
    name: Labeling Specialist
    human_only: true
  # ... remaining roles

users:
  - user_id: USR-SYN-05
    display_name: Synthetic Person 05
    roles: [LABELING_SPECIALIST]
    synthetic: true
  # ... remaining users
```

## 5. How other documents use REF

| Used by | REF lists |
|---|---|
| All headers | `roles`, `users` (owner, approvals) |
| LCS, RTM | `users`, `roles` (verification and assessment blocks) |
| LCS | `symbols` |
| RTM | `regulatory_sources`, `markets`, `languages` |
| LCM | `markets`, `languages`, `packaging` |

Rule V-17 checks that every such ID resolves in the REF revision in the manifest.
