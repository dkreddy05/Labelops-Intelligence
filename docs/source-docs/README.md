# Source Documents — Overview

> **SYNTHETIC — NOT REAL DATA.** Every document described here is an
> illustrative prototype for LabelOps Intelligence. Product data, requirements,
> symbols, sources, people and approvals are invented for demonstration. They
> describe no real product, manufacturer, regulation or person.

Revised 2026-12-07 to resolve the findings of
[01-source-document-consistency-report](../architecture/01-source-document-consistency-report.md).
Each finding's resolution is listed in
[02-consistency-report-resolution](../architecture/02-consistency-report-resolution.md).

## 1. Purpose

The Impact Engine can only be as trustworthy as its inputs. These source
documents are the **systems of record** from which the Neo4j knowledge graph is
built. Every node and relationship in the graph points back to a specific
location in one of them (§5).

Three principles apply to every document:

- **Released revisions are immutable.** A change creates a new revision; the old one is kept ([ADR-0001](../decisions/ADR-0001-revision-storage-and-baseline-manifest.md)).
- **Human decisions made after release are not edits.** Link reviews, ECO lifecycle
  transitions and change approvals are append-only audit records in PostgreSQL
  ([ADR-0002](../decisions/ADR-0002-human-decisions-and-eco-lifecycle.md)).
- **Identity is independent of revision.** `LE-014` is the same entity in every
  LCS revision. Its content is versioned by the document revision
  ([ADR-0003](../decisions/ADR-0003-identity-and-relationship-naming.md)).

## 2. The six source documents

| # | Document | Doc ID | Source of truth for | Owner role |
|---|---|---|---|---|
| 1 | [Product Specification](01-product-specification.md) | `PS-CF3018` | Product, variants, parameters and per-variant values | `ENGINEERING_LEAD` |
| 2 | [Engineering Change Order](02-engineering-change-order.md) | `ECO-1042` | A *proposed* change to parameter values (the request, not the decision) | `MANUFACTURING_ENGINEER` (requester) |
| 3 | [Label Content Specification](03-label-content-specification.md) | `LCS-CF3018` | Label elements and the parameters each one is derived from | `LABELING_LEAD` |
| 4 | [Regulatory Traceability Matrix](04-regulatory-traceability-matrix.md) | `RTM-CF3018` | Requirements (synthetic placeholders), their markets, and which elements satisfy them | `REGULATORY_AFFAIRS_LEAD` |
| 5 | [Label Configuration Matrix](05-label-configuration-matrix.md) | `LCM-CF3018` | Labels, label revisions, and which revision is used per variant, market, language and packaging | `LABELING_LEAD` |
| 6 | [Reference Data](06-reference-data.md) | `REF-LABELOPS` | Shared lists: markets, languages, packaging, symbols, regulatory sources, roles, synthetic users | `QUALITY` |

One-line role of each:

- **PS** says *what the product is*.
- **ECO** says *what someone proposes to change*.
- **LCS** says *what the label says, and why*.
- **RTM** says *why the label must say it, and where*.
- **LCM** says *which physical label revision is used where*.
- **REF** gives *the shared vocabulary all of them use*.

## 3. Entities and relationships

Relationship names and directions follow decision D2 ([ADR-0003](../decisions/ADR-0003-identity-and-relationship-naming.md)).

```mermaid
flowchart LR
    PROD[Product] -- HAS_VARIANT --> VAR[ProductVariant]
    VAR -- HAS_PARAMETER --> PARAM[Parameter]
    ECO[ECO] -- HAS_CHANGE --> CHG[ChangeLine]
    CHG -- PROPOSES_CHANGE_TO --> PARAM
    LE[LabelElement] -- DERIVED_FROM --> PARAM
    LE -- USES_SYMBOL --> SYM[Symbol]
    SRC[RegulatorySource] -- DEFINES --> REQ[Requirement]
    REQ -- APPLIES_IN --> MKT[Market]
    REQ -- SATISFIED_BY --> LE
    LBL[Label] -- HAS_REVISION --> LREV[LabelRevision]
    LREV -- SUPERSEDES --> LREV
    LREV -- CONTAINS --> LE
    CFG[LabelConfiguration] -- CONFIGURES --> VAR
    CFG -- FOR_MARKET --> MKT
    CFG -- IN_LANGUAGE --> LANG[Language]
    CFG -- USES_PACKAGING --> PKG[Packaging]
    CFG -- USES_REVISION --> LREV
```

| Relationship | From → To | Properties | Declared in | Evidence locator | Judgement-based |
|---|---|---|---|---|---|
| `HAS_VARIANT` | Product → ProductVariant | — | PS | `#VAR-…` | No |
| `HAS_PARAMETER` | ProductVariant → Parameter | `value` | PS | `#PARAM-…/VAL-NN` | No |
| `HAS_CHANGE` | ECO → ChangeLine | — | ECO | `#CHG-NN` | No |
| `PROPOSES_CHANGE_TO` | ChangeLine → Parameter | `old_value`, `new_value`, resolved variants | ECO | `#CHG-NN` | No |
| `DERIVED_FROM` | LabelElement → Parameter | `derivation_type`, verification | LCS | `#LE-NNN/DF-NN` | **Yes** |
| `USES_SYMBOL` | LabelElement → Symbol | `when_value` | LCS | `#LE-NNN/DF-NN` | No (follows its `DERIVED_FROM` link) |
| `DEFINES` | RegulatorySource → Requirement | — | RTM | `#REQ-…` | No |
| `APPLIES_IN` | Requirement → Market | — | RTM | `#REQ-…` | No |
| `SATISFIED_BY` | Requirement → LabelElement | `market`, verification | RTM | `#ROW-NNN` | **Yes** |
| `HAS_REVISION` | Label → LabelRevision | — | LCM | `#LBL-…/REV-X` | No |
| `SUPERSEDES` | LabelRevision → LabelRevision | — | LCM | `#LBL-…/REV-X` | No |
| `CONTAINS` | LabelRevision → LabelElement | — | LCM | `#LBL-…/REV-X` | No |
| `CONFIGURES` | LabelConfiguration → ProductVariant | — | LCM | `#CFG-NNN` | No |
| `FOR_MARKET`, `IN_LANGUAGE`, `USES_PACKAGING`, `USES_REVISION` | LabelConfiguration → Market / Language / Packaging / LabelRevision | — | LCM | `#CFG-NNN` | No |

Rules for relationships:

- **Link identity** = (evidence reference, relationship type, target). This identifies
  every link uniquely. Judgement-based links additionally have their own locator
  (`DF-NN`, `ROW-NNN`), so a verification decision always applies to exactly one link.
- **A proposal is not a fact.** `PROPOSES_CHANGE_TO` never alters a
  `HAS_PARAMETER` value. Values change only when a new PS revision is released
  after a human approves the change (ADR-0002).
- **`SATISFIED_BY` is market-scoped.** An element satisfies a requirement in a
  specific market, never in all markets by default.
- **Impact traversal** follows: ECO → ChangeLine → Parameter ← LabelElement ←
  LabelRevision (`CURRENT` only) ← LabelConfiguration (`ACTIVE` only) → Market,
  Language, Packaging; and LabelElement ← Requirement (per market).
  The classification rules themselves are specified separately in
  `docs/impact-engine/` (next phase).

## 4. Identifiers

Decision D1, [ADR-0003](../decisions/ADR-0003-identity-and-relationship-naming.md).

### 4.1 Local IDs, global keys, revision independence

- Every ID in the tables below is a **local ID**, unique within its scope.
- The **global key** used by the graph is `<scope>:<local ID>`:
  - product-scoped entities use the product token: `CF3018:LE-014`;
  - reference-data entities use `REF`: `REF:MKT-EU`;
  - nested IDs keep their path: `CF3018:LE-014/DF-02`.
- The **product token** is the product reference with hyphens removed:
  `CF-3018` → `CF3018`.
- **Identity does not include the revision.** `CF3018:LE-014` is one entity
  across `LCS-CF3018@B` and `LCS-CF3018@C`. Evidence references carry the revision.
- The characters `@`, `#`, `:` and `|` are reserved and never appear inside an ID
  (`|` separates the parts of a graph `link_uid`, ADR-0004).

### 4.2 Source-system IDs

Any entity may carry `external_refs: [{source_system, source_record_id}]`
(for example a PLM item number or a design-history record). External IDs are
**never** used as internal keys. Synthetic source systems end in `-SYN`.

### 4.3 Patterns

| Entity | Pattern (regex) | Example | Scope |
|---|---|---|---|
| Product reference | `^[A-Z]{2}-\d{4}$` | `CF-3018` | Global |
| Product token | `^[A-Z]{2}\d{4}$` (product reference without hyphens) | `CF3018` | — |
| Document (product) | `^(PS\|LCS\|RTM\|LCM)-[A-Z]{2}\d{4}$` | `PS-CF3018` | Global |
| Document (ECO) | `^ECO-\d{4}$` | `ECO-1042` | Global |
| Document (reference data) | `^REF-[A-Z]+$` | `REF-LABELOPS` | Global |
| Document revision | `^[A-Z]$` | `B` | Document |
| Approval | `^APR-SYN-\d{4}$` | `APR-SYN-0001` | Document |
| Variant | `^VAR-[A-Z]{2}\d{4}-\d+\.\dx\d+$` | `VAR-CF3018-3.0x18` | Product |
| Parameter | `^PARAM-[A-Z0-9]+(-[A-Z0-9]+)*$` | `PARAM-STERIL-METHOD` | Product |
| Parameter value | `^VAL-\d{2}$` | `PARAM-STERIL-METHOD/VAL-01` | Parameter |
| Change line | `^CHG-\d{2}$` | `CHG-01` | ECO |
| Label element | `^LE-\d{3}$` | `LE-014` | Product |
| Derivation link | `^DF-\d{2}$` | `LE-014/DF-02` | Label element |
| Requirement (synthetic) | `^REQ-SYN-\d{3}$` | `REQ-SYN-001` | Product |
| Trace row | `^ROW-\d{3}$` | `ROW-001` | RTM |
| Label | `^LBL-(CARTON\|POUCH\|IFU)-\d{3}$` | `LBL-IFU-002` | Product |
| Label revision | `^REV-[A-Z]$` | `LBL-IFU-002/REV-A` | Label |
| Label configuration | `^CFG-\d{3}$` | `CFG-008` | Product |
| Artwork (external) | `^ART-SYN-\d{4}$` plus a separate `artwork_revision` `^[A-Z]$` | `ART-SYN-0302`, revision `A` | Artwork system |
| Market | `^MKT-[A-Z]{2}$` | `MKT-EU` | REF |
| Language | `^LANG-[a-z]{2}(-[A-Z]{2})?$` | `LANG-fr`, `LANG-de-AT` | REF |
| Packaging | `^PKG-[A-Z]+$` | `PKG-CARTON` | REF |
| Symbol (synthetic) | `^SYM-SYN-[A-Z0-9]+(-[A-Z0-9]+)*$` | `SYM-SYN-STERILE-R` | REF |
| Regulatory source (synthetic) | `^SRC-SYN-\d{3}$` | `SRC-SYN-001` | REF |
| Role | `^[A-Z]+(_[A-Z]+)*$` | `LABELING_SPECIALIST` | REF |
| User (synthetic) | `^USR-SYN-\d{2}$` | `USR-SYN-05` | REF |

Notes:

- The middle token of a label ID (`CARTON`, `POUCH`, `IFU`) is a **mnemonic only**.
  The authoritative facts are the label's `document_kind` and each configuration's
  `packaging`.
- The `-SYN` marker in requirement, symbol, source, artwork, user and approval
  IDs makes synthetic records obvious wherever they appear.

## 5. Evidence references

### 5.1 Grammar

| Form | Pattern | Example | Used for |
|---|---|---|---|
| Document reference | `<doc_id>@<revision>` | `PS-CF3018@B` | Pinning a whole document revision (`baseline`, `sources`, `supersedes`) |
| Item reference | `<doc_id>@<revision>#<locator>` | `LCS-CF3018@B#LE-014/DF-02` | Pointing to one item or link |

- A locator is a local ID or a path of local IDs joined by `/`.
- Inside a document, **bare IDs** are used for (a) items in the same document and
  (b) reference-data entities (`MKT-EU`, `LANG-fr`, `SYM-SYN-STERILE-R`).
  Everything in *another product document* is referenced with an item reference.
- `{PARAM-…}` placeholders in LCS text are bare IDs. They resolve against the
  LCS's own `product_spec` revision.
- Artwork is **not** a source document. It is recorded as two fields,
  `artwork_id` and `artwork_revision`, never as an evidence reference.

### 5.2 Verification block (judgement-based links)

```yaml
verification:
  status: VERIFIED               # VERIFIED | UNVERIFIED | REJECTED
  origin: HUMAN                  # HUMAN | AI_SUGGESTED | LEGACY_IMPORT  (required)
  reviewer_role: LABELING_SPECIALIST   # required unless UNVERIFIED
  reviewer_id: USR-SYN-05              # required unless UNVERIFIED
  reviewed_on: 2026-06-10              # required unless UNVERIFIED
  rationale: "..."                     # required for REJECTED
  suggested_by: "AI-ASSIST-SYN 0.0 (synthetic placeholder)"  # required if AI_SUGGESTED
  suggested_on: 2026-06-08                                   # required if AI_SUGGESTED
```

- `AI_SUGGESTED` links start as `UNVERIFIED`. Only a human (a REF role and user)
  can make them `VERIFIED` or `REJECTED`.
- The block records the status **at release**. Later human decisions are
  append-only review records in PostgreSQL (ADR-0002). The **effective status**
  of a link is the latest review record, or the document status if there is none.
  The impact run records which one it used.
- **Releasing a document does not verify the judgement-based links inside it.**
  Document approval and link verification are separate acts.

| Status | Meaning | Treatment |
|---|---|---|
| `VERIFIED` | A human confirmed the link | Traversed. Counts as coverage |
| `UNVERIFIED` | Stated, not yet confirmed (AI-suggested, legacy) | Traversed, but can never on its own produce a definite change finding. Counts as coverage |
| `REJECTED` | A human found that the link does not hold | Not traversed. Listed in the impact report as an excluded link. Does **not** count as coverage |

How link status and `derivation_type` combine into findings is defined in the
Impact Engine rules (next phase). Decision D10 fixes one rule already: a
`VERIFIED` link with `derivation_type: INDIRECT` yields `REVIEW_REQUIRED`, not
`MUST_CHANGE`.

### 5.3 Assessment block (explicit "not applicable" decisions)

Used by `no_requirement` (LCS) and `non_label_parameters` (LCS):

```yaml
assessment:
  rationale: "..."
  assessed_by_role: LABELING_SPECIALIST
  assessed_by_id: USR-SYN-05
  assessed_on: 2026-06-10
```

### 5.4 Coverage (decision D11)

An item is **covered** when it has at least one link whose effective status is
not `REJECTED`. Every coverage rule in §7 uses this definition.

## 6. Document format and storage

- **Format:** YAML.
- **Storage:** one file per document revision, named `<doc_id>@<revision>.yaml`,
  e.g. `PS-CF3018@B.yaml` (ADR-0001). Folder: `data/synthetic/source-docs/`
  (O-1, closed in Stage 1 decision S3).
- A file with `status: RELEASED` is never edited again.

Common header:

| Field | Type | Required | Notes |
|---|---|---|---|
| `doc_id` | string | yes | §4.3 |
| `doc_type` | enum | yes | `PRODUCT_SPEC`, `ECO`, `LABEL_CONTENT_SPEC`, `REG_TRACE_MATRIX`, `LABEL_CONFIG_MATRIX`, `REFERENCE_DATA` |
| `title` | string | yes | |
| `revision` | string | yes | §4.3 |
| `status` | enum | yes | `DRAFT`, `IN_REVIEW`, `RELEASED`, `SUPERSEDED` (document lifecycle only, never change approval) |
| `effective_date` | date | if `RELEASED` | ISO 8601 |
| `supersedes` | document reference | no | e.g. `PS-CF3018@A` |
| `product_ref` | string | yes, except `REFERENCE_DATA` | `CF-3018` |
| `owner_role` | role | yes | REF role |
| `synthetic` | boolean | yes | Must be `true` |
| `synthetic_notice` | string | yes | `"SYNTHETIC — NOT REAL DATA"` |
| `approvals` | list | if `RELEASED` | `approval_id`, `role`, `approver_id`, `date`. Human REF users only, never an AI |
| `change_history` | list | yes | `revision`, `date`, `summary`, `eco_ref` (document reference, if the revision implements an ECO) |

There is no content hash inside a file (a file cannot hash itself). The hash is
computed when a document-set manifest is frozen (§7.1).

Status vocabularies used across documents:

| Applies to | Values |
|---|---|
| Document revision | `DRAFT`, `IN_REVIEW`, `RELEASED`, `SUPERSEDED` |
| Variant, label, label configuration | `ACTIVE`, `INACTIVE` |
| Label revision | `CURRENT`, `SUPERSEDED` |

## 7. Document-set manifest and validation

### 7.1 Manifest (ADR-0001)

Validation and impact runs always work on a **frozen manifest**, never on
"whatever files are there". A manifest records:

- one revision of each document, with its SHA-256 content hash;
- the status each revision had at freeze time;
- the ruleset version of the rules below (currently `SRC-RULES 1.0.0`).

A manifest is immutable. Re-validating an old manifest uses the statuses
recorded in it, so superseded revisions stay valid for historical runs.

### 7.2 Severities

| Severity | Effect |
|---|---|
| `ERROR` | The manifest cannot be frozen |
| `GAP` | The manifest can be frozen. The gap is recorded and reported, never dropped silently |
| `INFO` | Recorded for downstream modules. Not a defect |

### 7.3 Cross-document rules (ruleset `SRC-RULES 1.0.0`)

| Rule | Check | Severity |
|---|---|---|
| V-01 | Header complete; `synthetic: true` on every document | ERROR |
| V-02 | IDs unique within their scope and match §4.3 | ERROR |
| V-03 | Every evidence reference resolves to a revision in the same manifest, and its locator exists | ERROR |
| V-04 | Every revision in the manifest was `RELEASED` at freeze time (the ECO under evaluation included) | ERROR |
| V-05 | Enumerated values valid | ERROR |
| V-06 | For every variant in an ECO change's resolved scope, `old_value` equals that variant's baseline value | ERROR |
| V-07 | ECO change lines reference an existing parameter and existing `ACTIVE` variants | ERROR |
| V-08 | Verification blocks complete per §5.2; reviewers are REF users holding the stated role | ERROR |
| V-09 | Every label element that uses product data has at least one non-`REJECTED` `derived_from` link | GAP |
| V-10 | Every label element is covered by at least one non-`REJECTED` RTM trace row, or has a `no_requirement` assessment | GAP |
| V-11 | For every requirement and every market in its `applies_in`, at least one non-`REJECTED` trace row exists | GAP |
| V-12 | Every label element is contained in at least one `CURRENT` revision of an `ACTIVE` label | GAP |
| V-13 | Every `ACTIVE` configuration's (market, language) pair is in the RTM's `market_language_scope` | GAP |
| V-14 | Every `ACTIVE` variant has at least one `ACTIVE` configuration | GAP |
| V-15 | Every PS parameter is covered by a non-`REJECTED` `derived_from` link or listed in `non_label_parameters` | GAP |
| V-16 | Revision alignment: ECO `baseline`, LCS `product_spec`, RTM `sources` and LCM `sources` reference the same PS, LCS, RTM and REF revisions that are in the manifest | ERROR |
| V-17 | Every market, language, packaging, symbol, source, role and user ID resolves in REF | ERROR |
| V-18 | A document has at most one `RELEASED` revision at any time; older revisions are `SUPERSEDED` | ERROR |

Per-document rules (`PS-`, `ECO-`, `LCS-`, `RTM-`, `LCM-`, `REF-`) add checks
specific to one document. They belong to the same ruleset version.

**Revision cascade.** When a new PS revision is released, V-16 prevents a new
manifest from being frozen until LCS, RTM and LCM have been re-released against
it. Old manifests are unaffected.

## 8. Demo storyline: ECO-1042

The data is designed so that ECO-1042 (`PARAM-STERIL-METHOD`: `EO` → `RADIATION`)
exercises every outcome:

| Seeded situation | Expected outcome |
|---|---|
| Sterilization symbol (`LE-010`) and sterilization statement (`LE-011`) have `VERIFIED` `CONDITIONAL` links to the parameter | `MUST_CHANGE` |
| The storage statement (`LE-014`, on cartons and IFUs) has an `UNVERIFIED`, AI-suggested `INDIRECT` link | `REVIEW_REQUIRED` |
| The French EU IFU configuration (`CFG-008`) has no RTM language coverage | `UNMAPPED_GAP` |
| The "do not resterilize" statement (`LE-015`) has a `REJECTED` link | Excluded, listed in the report |

The full expected outcome (the test oracle) is in
[05 §6](05-label-configuration-matrix.md#6-expected-impact-of-eco-1042-test-oracle).

## 9. What findings are not (decision D12)

Every impact report carries this statement:

> Impact findings are traceability results computed from synthetic source
> documents. They are not regulatory determinations, compliance findings or
> evidence of non-compliance. `MUST_CHANGE` means the documented links indicate
> that content changes **if** the proposed change is approved. Only authorized
> humans approve changes and release labels. Requirements marked
> `SYNTHETIC_PLACEHOLDER` are not real regulatory requirements.

## 10. Files

| File | Content |
|---|---|
| `README.md` | This overview |
| `01-product-specification.md` | PS |
| `02-engineering-change-order.md` | ECO, change event contract |
| `03-label-content-specification.md` | LCS |
| `04-regulatory-traceability-matrix.md` | RTM |
| `05-label-configuration-matrix.md` | LCM, expected impact of ECO-1042 |
| `06-reference-data.md` | REF |

## 11. Decisions

| # | Decision | Status |
|---|---|---|
| 1 | YAML is the canonical format | Approved 2026-12-07 |
| 2 | Demo scope: 1 variant, 2 markets, 3 languages | Approved 2026-12-07 |
| 3 | Verification statuses `VERIFIED`, `UNVERIFIED`, `REJECTED` | Approved 2026-12-07 |
| D1 | Product-scoped global keys; product token = product reference without hyphens; `external_refs` for source-system IDs; identity independent of revision (§4, ADR-0003) | Approved 2026-12-07 |
| D2 | Relationship names and directions as in §3 (ADR-0003) | Approved 2026-12-07 |
| D3 | Markets, languages (optional region), packaging, symbols, roles and users are reference entities in `REF-LABELOPS` | Approved 2026-12-07 |
| D4 | Regulatory sources are placeholder-only `SRC-SYN-` entities in REF; no real source is named | Approved 2026-12-07 |
| D5 | Label revision history is held in the LCM as label revision records | Approved 2026-12-07 |
| D6 | One file per document revision (ADR-0001) | Approved 2026-12-07 |
| D7 | ECO lifecycle state, CCB decisions and link review decisions are PostgreSQL audit records; released documents never change (ADR-0002) | Approved 2026-12-07 |
| D8 | Frozen manifest with content hashes and a ruleset version; historical manifests validated against recorded statuses (ADR-0001) | Approved 2026-12-07 |
| D9 | ECO approval requires a linked impact run with a human decision on every finding (ADR-0002) | Approved 2026-12-07 |
| D10 | `VERIFIED` + `INDIRECT` → `REVIEW_REQUIRED`; full rules in `docs/impact-engine/` | Approved 2026-12-07 |
| D11 | Coverage = at least one non-`REJECTED` link (§5.4) | Approved 2026-12-07 |
| D12 | Keep `MUST_CHANGE`; mandatory disclaimer (§9) | Approved 2026-12-07 |
| D13 | One value per variant; `ALL_ACTIVE` scope expanded to explicit variants at load and recorded in the run | Approved 2026-12-07 |

Open items:

| # | Item | Owner |
|---|---|---|
| O-1 | ~~Folder for the YAML data files~~ — closed: `data/synthetic/source-docs/` (Stage 1, S3) | Tech lead |
| O-2 | Central controlled vocabulary for parameter `allowed_values` | Labeling + Engineering |
| O-3 | Record-level synthetic flag for when real and synthetic data are mixed | Architect |
| O-4 | Impact Engine classification rules and report contract (next phase) | Labeling + Regulatory Affairs, with the engine lead |
