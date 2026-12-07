# Source Documents — Overview

> **SYNTHETIC — NOT REAL DATA.** Every document described here is an
> illustrative prototype for LabelOps Intelligence. Product data, requirements
> and approvals are invented for demonstration and describe no real product,
> manufacturer or regulation.

## 1. Purpose

The Impact Engine can only be as trustworthy as its inputs. These five source
documents are the **systems of record** from which the Neo4j knowledge graph is
built. Every node and relationship in the graph must point back to a specific
location in one of these documents (see §5 Evidence references).

This overview defines what all five documents have in common: their roles,
relationships, identifiers, evidence format and cross-document validation rules.
Each document then gets its own detailed specification file.

## 2. The five documents

| # | Document | Doc ID | Source of truth for | Typical owner |
|---|---|---|---|---|
| 1 | Product Specification | `PS-CF3018` | Product variants and their technical parameters (e.g. sterilization method) | R&D / Engineering |
| 2 | Engineering Change Order | `ECO-1042` | A proposed or approved change to one or more product parameters | Change Control Board |
| 3 | Label Content Specification | `LCS-CF3018` | Label elements (text, symbols, data fields) and which parameter each one is derived from | Labeling |
| 4 | Regulatory Traceability Matrix | `RTM-CF3018` | Which labeling requirements apply in which markets, and which label elements satisfy them | Regulatory Affairs |
| 5 | Label Configuration Matrix | `LCM-CF3018` | Which label elements appear on which physical label/IFU, per variant, market and language | Labeling / Artwork |

One-line summary of each document's role:

- **PS** says *what the product is*.
- **ECO** says *what is changing*.
- **LCS** says *what the label says, and why*.
- **RTM** says *why the label must say it, and where*.
- **LCM** says *where each label element physically appears*.

## 3. Relationship model

```mermaid
flowchart LR
    ECO[ECO-1042<br/>Change Order] -- MODIFIES --> PARAM[Product Parameter<br/>in PS-CF3018]
    PARAM -- BELONGS_TO --> VAR[Product Variant<br/>in PS-CF3018]
    LE[Label Element<br/>in LCS-CF3018] -- DERIVED_FROM --> PARAM
    REQ[Requirement<br/>in RTM-CF3018] -- SATISFIED_BY --> LE
    REQ -- APPLIES_IN --> MKT[Market]
    LBL[Label / IFU Item<br/>in LCM-CF3018] -- CONTAINS --> LE
    LBL -- FOR_VARIANT --> VAR
    LBL -- FOR_MARKET --> MKT
    LBL -- IN_LANGUAGE --> LANG[Language]
```

Graph traversal for an impact run follows these edges:
**ECO → Parameter → Label Elements → Requirements / Labels → Markets & Languages.**

Each relationship is *declared in exactly one document*. That document is its
evidence source:

| Relationship | Declared in | Evidence locator points to |
|---|---|---|
| `MODIFIES` (ECO → Parameter) | ECO | ECO change line |
| `BELONGS_TO` (Parameter → Variant) | PS | PS parameter row |
| `DERIVED_FROM` (Label Element → Parameter) | LCS | LCS element entry |
| `SATISFIED_BY` (Requirement → Label Element) | RTM | RTM matrix row |
| `APPLIES_IN` (Requirement → Market) | RTM | RTM matrix row |
| `CONTAINS`, `FOR_VARIANT`, `FOR_MARKET`, `IN_LANGUAGE` | LCM | LCM matrix row |

## 4. Identifier scheme

IDs are stable, human-readable and never reused. A revision change keeps the ID.

| Entity | Pattern | Example |
|---|---|---|
| Document | `<TYPE>-<PRODUCT>` (ECO: `ECO-<number>`) | `PS-CF3018`, `ECO-1042` |
| Product | `<product ref>` | `CF-3018` |
| Variant | `VAR-<product>-<diameter>x<length>` | `VAR-CF3018-3.0x18` |
| Parameter | `PARAM-<NAME>` | `PARAM-STERIL-METHOD` |
| Label element | `LE-<NNN>` | `LE-014` |
| Requirement (synthetic) | `REQ-SYN-<NNN>` | `REQ-SYN-007` |
| Market | `MKT-<code>` | `MKT-EU` |
| Language | `LANG-<ISO 639-1>` | `LANG-de` |
| Label / IFU item | `LBL-<type>-<NNN>` | `LBL-CARTON-001`, `LBL-IFU-001` |
| ECO change line | `CHG-<NN>` (scoped to its ECO) | `ECO-1042#CHG-01` |

The `REQ-SYN-` prefix makes it obvious that a requirement is a synthetic
placeholder and not a real regulatory clause.

## 5. Evidence references

Every relationship, and every value that the Impact Engine relies on, carries
an evidence reference:

```
<doc_id>@<revision>#<locator>
```

| Part | Meaning | Example |
|---|---|---|
| `doc_id` | Source document | `LCS-CF3018` |
| `revision` | Exact document revision. Required, so the evidence is pinned and reproducible. | `B` |
| `locator` | Item ID or matrix row inside that revision | `LE-014` |

Example: `LCS-CF3018@B#LE-014` means "label element LE-014 as defined in
revision B of the Label Content Specification".

Each relationship also records a **verification status**:

| Status | Meaning | Engine behavior (later stage) |
|---|---|---|
| `VERIFIED` | A named human role confirmed the link. Reviewer and date are recorded. | Used for `MUST_CHANGE` decisions |
| `UNVERIFIED` | The link is stated but not yet confirmed (e.g. AI-suggested or legacy data) | Downgraded to `REVIEW_REQUIRED` |
| `REJECTED` | A named human role reviewed the link and found it does not hold. Reviewer, date and rationale are recorded. | Not traversed, but listed in the impact report so the exclusion is visible |

Wherever a document declares a judgement-based link (LCS `derived_from`, RTM
trace rows), it uses the same verification block:

```yaml
verification:
  status: VERIFIED          # VERIFIED | UNVERIFIED | REJECTED
  reviewer_role: Labeling Specialist   # required unless UNVERIFIED
  reviewed_on: 2026-05-20              # required unless UNVERIFIED
  rationale: "..."                     # required for REJECTED
  origin: HUMAN             # HUMAN | AI_SUGGESTED | LEGACY_IMPORT
```

`origin: AI_SUGGESTED` links always start as `UNVERIFIED`. Only a human can
move them to `VERIFIED` or `REJECTED`.

Links declared structurally in a released document (PS `applies_to`, LCM label
rows) are verified by that document's human approval and need no block.

A link that *should* exist but is missing is not a status. It is detected by
validation and reported as an `UNMAPPED_GAP` (see §7).

## 6. Common document format

**Canonical format: YAML**, one file per document. YAML is human-readable,
diff-friendly in git, and maps directly onto Pydantic models later. A rendered
Markdown view can be generated from it if needed.

Every document starts with the same header block:

| Field | Type | Required | Notes |
|---|---|---|---|
| `doc_id` | string | yes | See §4 |
| `doc_type` | enum | yes | `PRODUCT_SPEC`, `ECO`, `LABEL_CONTENT_SPEC`, `REG_TRACE_MATRIX`, `LABEL_CONFIG_MATRIX` |
| `title` | string | yes | |
| `revision` | string | yes | Letters: `A`, `B`, `C` … |
| `status` | enum | yes | `DRAFT`, `IN_REVIEW`, `RELEASED`, `SUPERSEDED` |
| `effective_date` | date | if RELEASED | ISO 8601 |
| `supersedes` | string | no | Previous revision |
| `product_ref` | string | yes | `CF-3018` |
| `synthetic` | boolean | yes | Must be `true` |
| `synthetic_notice` | string | yes | `"SYNTHETIC — NOT REAL DATA"` |
| `approvals` | list | if RELEASED | Role, placeholder name, date. Humans only, never an AI. |
| `change_history` | list | yes | Revision, date, summary, ECO reference if any |

## 7. Cross-document validation rules

These rules run **before** any data enters the graph. Severity:

- **ERROR**: the document set is rejected.
- **GAP**: the data loads, but an `UNMAPPED_GAP` finding is recorded. Gaps are
  never dropped silently.

| Rule | Check | Severity |
|---|---|---|
| V-01 | Header complete, `synthetic: true` present on every document | ERROR |
| V-02 | IDs unique within their scope and match the §4 patterns | ERROR |
| V-03 | Every evidence reference resolves to an existing doc, revision and locator | ERROR |
| V-04 | Evidence references point to `RELEASED` revisions (`DRAFT` only allowed for the ECO under evaluation) | ERROR |
| V-05 | Enumerated values (status, verification status, etc.) are valid | ERROR |
| V-06 | ECO `old_value` equals the parameter's value in the referenced released PS revision | ERROR |
| V-07 | ECO references an existing parameter and variant(s) in PS | ERROR |
| V-08 | Every `VERIFIED` or `REJECTED` relationship names a reviewer role and date; `REJECTED` also requires a rationale | ERROR |
| V-09 | Every LCS label element derived from product data names its source parameter | GAP |
| V-10 | Every LCS label element is satisfied-by at least one RTM requirement, or is explicitly marked `no_requirement` with a rationale | GAP |
| V-11 | Every RTM requirement is satisfied by at least one label element | GAP |
| V-12 | Every LCS label element appears on at least one LCM label item | GAP |
| V-13 | Every LCM (market, language) pair is covered by RTM for that market | GAP |
| V-14 | Every variant in PS has at least one LCM label item | GAP |
| V-15 | Every PS parameter is either the source of at least one LCS label element, or listed in the LCS as assessed "not label-relevant" with a rationale | GAP |

Validation output is stored with the impact run, so a reader can always see
which gaps existed when a decision was made.

## 8. Demo storyline: ECO-1042

The documents are designed so that ECO-1042 deliberately exercises all three
finding classes:

| Seeded situation | Expected finding |
|---|---|
| Sterilization label elements (e.g. carton sterilization symbol, IFU sterilization statement) are `DERIVED_FROM` `PARAM-STERIL-METHOD` with `VERIFIED` links | `MUST_CHANGE` |
| One element (e.g. an IFU storage/handling statement) has only an `UNVERIFIED` link to the parameter | `REVIEW_REQUIRED` |
| One translated label (one language in one market) has no RTM coverage | `UNMAPPED_GAP` |
| One element (the "do not resterilize" statement) has a `REJECTED` link to the parameter | Not in scope, but listed in the report as an excluded link |

The full expected outcome is consolidated in
[05-label-configuration-matrix.md §6](05-label-configuration-matrix.md#6-expected-impact-of-eco-1042-test-oracle).

Exact element lists, markets and languages are defined in the individual
document specifications. The expected findings act as a test oracle for the
future Impact Engine.

## 9. Planned files

| File | Content |
|---|---|
| `README.md` | This overview |
| `01-product-specification.md` | PS fields, rules, CF-3018 example |
| `02-engineering-change-order.md` | ECO fields, rules, ECO-1042 example |
| `03-label-content-specification.md` | LCS fields, rules, label elements |
| `04-regulatory-traceability-matrix.md` | RTM fields, rules, synthetic requirements |
| `05-label-configuration-matrix.md` | LCM fields, rules, label items per variant, market and language |

The synthetic YAML data files themselves come after these specifications are approved.

## 10. Decisions

| # | Decision | Status |
|---|---|---|
| 1 | YAML is the canonical format for all five documents, matrices included | Approved 2026-12-07 |
| 2 | Demo scope: 1 variant, 2–3 markets, 3–4 languages | Approved 2026-12-07 |
| 3 | Verification statuses: `VERIFIED`, `UNVERIFIED`, `REJECTED` | Approved 2026-12-07 |
