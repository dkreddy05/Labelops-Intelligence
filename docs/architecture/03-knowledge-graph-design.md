# Knowledge Graph Design — LabelOps Impact Engine

> **Status: APPROVED design (2026-12-07).** Decisions G1–G13 were approved as
> recommended (§13). The [ADR-EXT] items are binding through
> [ADR-0004](../decisions/ADR-0004-neo4j-graph-model.md). No database, schema or code has been created. All data shown
> is **synthetic**. Graph connectivity is never a regulatory determination
> (`docs/source-docs/README.md` §9).

| Item | Value |
|---|---|
| Date | 2026-12-07 |
| Approved | 2026-12-07, all recommendations in §13 |
| Baseline | commit `b929ccc` |
| Inputs | `CLAUDE.md`; `docs/source-docs/` README and 01–06; ADR-0001, ADR-0002, ADR-0003 (accepted, binding) |

**Reviewers**

| Code | Reviewer | Focus |
|---|---|---|
| R0 | Main session | Independent analysis, consolidation |
| R1 | `ecc:architect` | Architecture, boundaries, PostgreSQL/FastAPI integration |
| R2 | `ecc:type-design-analyzer` | Nodes, properties, relationships, identifiers, constraints |
| R3 | `ecc:planner` | Phased plan, validation, risks |

**Markers**

| Marker | Meaning |
|---|---|
| [ADR-EXT] | Extends an accepted ADR; recorded in ADR-0004 |
| [DECISION Gx] | Decision recorded in §13 |

---

## 1. Graph architecture

### 1.1 Principles

1. **Neo4j holds only the dependency graph.** It contains the entities and
   relationships of ADR-0003 §5, as stated in released source documents, plus
   minimal build metadata.
2. **PostgreSQL is the system of record.** It holds manifests, validation
   output, link reviews, ECO lifecycle, CCB decisions, impact runs, findings,
   finding decisions and audit events (ADR-0001, ADR-0002).
3. **The graph is a reproducible projection.** It can be rebuilt at any time
   from the hashed YAML files listed in a frozen manifest.
4. **Only the graph loader writes to Neo4j.** The Impact Engine, report APIs and
   AI components use read-only sessions. Neo4j Community has no fine-grained
   access control, so this is enforced in code (R1).
5. **Nothing inferred is stored as a fact.**
   - No derived or shortcut edges are stored (no `AFFECTS` or `IMPACTS`).
   - `PROPOSES_CHANGE_TO` is a proposal and never alters `HAS_PARAMETER.value`.
   - AI suggestions made after release go to PostgreSQL only (R1, R2).
6. **Connectivity is not compliance.** A path is a traceability result, never a
   regulatory finding.

### 1.2 Graph versioning: build-partitioned graph [ADR-EXT] [DECISION G1]

A **build** is the graph loaded from exactly one frozen manifest by one loader version.

- `build_id` = manifest ID + loader version. This is the graph version of ADR-0001 §6.
- **Every node and relationship carries `build_id`.** Uniqueness is (`build_id`,
  `key`) for nodes and (`build_id`, `link_uid`) for relationships.
- A completed build is **never modified**.
- **Each manifest gets its own build.** A manifest contains one revision per
  document, so within a build every entity has exactly one content version
  (README §7.1). The ECO is part of the manifest, so each ECO revision gets its own build.
- **Historical label revisions** (e.g. `LBL-CARTON-001/REV-B`) stay in the build
  as nodes, but are not traversed for impact.
- **Superseded document revisions** (e.g. `PS-CF3018@A`) appear only in builds of
  older manifests, or after a rebuild from their files.
- A `GraphBuild` marker node per build records the manifest, loader version,
  checksum and state. Queries run only against `COMPLETE` builds (R1).
- A **graph checksum** (hash of the canonically sorted nodes and relationships)
  is stored with the build record. Every impact run records it and checks it
  before running (R1).

| Option | Verdict | Reason |
|---|---|---|
| (a1) One Neo4j database per manifest | Not possible on Community | Multi-database is Enterprise-only. The same loader could target it later without a design change |
| **(a2) Build-partitioned graph (`build_id`)** | **Recommended** (R1, R3; R2's "one graph per manifest" model) | Works on Community. Strong reproducibility. No temporal predicates in queries |
| (b) One cumulative graph with `valid_from`/`valid_to` | Rejected (R1, R2) | Manifests are sets, not a timeline. Loads would mutate existing nodes. Cross-version leaks are easy |
| (c) Rebuild on demand | Kept as the recovery and audit path | Needs a deterministic loader; loader versions are pinned as container image tags |

Retention: old builds may be deleted under a retention policy [DECISION G9].
Completed impact runs never need their build again, because reports are served
from PostgreSQL.

### 1.3 Module boundaries (modular monolith, FastAPI)

| Module | Responsibility | Writes |
|---|---|---|
| `source_docs` | Parse YAML into Pydantic models, validate (`SRC-RULES`), freeze manifests | PostgreSQL |
| `graph_loader` | Build a graph from a frozen manifest ID; verify hashes; idempotent load; checksum | Neo4j (only writer); PostgreSQL build records |
| `impact_engine` | Take a change event; check the build; snapshot statuses; traverse; classify; write one run record | PostgreSQL only |
| `reports` | Serve runs and findings, from PostgreSQL only | — |
| `graph_query` | Read-only exploration, with `build_id` mandatory | — |

---

## 2. Node catalogue

| # | Label | Key example | Scope | Source | Notes |
|---|---|---|---|---|---|
| 1 | `Product` | `CF3018` [DECISION G3] | Product | PS §2.1 | |
| 2 | `ProductVariant` | `CF3018:VAR-CF3018-3.0x18` | Product | PS §2.2 | |
| 3 | `Parameter` | `CF3018:PARAM-STERIL-METHOD` | Product | PS §2.3 | Values live on `HAS_PARAMETER` |
| 4 | `ECO` | `ECO-1042` [DECISION G3] | Global | ECO §4 | Never holds lifecycle state (ADR-0002) |
| 5 | `ChangeLine` | `ECO-1042/CHG-01` [DECISION G3] | ECO | ECO §4.3 | |
| 6 | `LabelElement` | `CF3018:LE-014` | Product | LCS §2.1 | Shared by many label revisions through `CONTAINS` |
| 7 | `Symbol` | `REF:SYM-SYN-STERILE-R` | REF | REF §2 | Synthetic |
| 8 | `RegulatorySource` | `REF:SRC-SYN-001` | REF | REF §2 | Placeholder only |
| 9 | `Requirement` | `CF3018:REQ-SYN-001` | Product | RTM §2.3 | `source_status` is mandatory in reports |
| 10 | `Market` | `REF:MKT-EU` | REF | REF §2 | |
| 11 | `Language` | `REF:LANG-fr` | REF | REF §2 | Optional region (`LANG-de-AT`) |
| 12 | `Packaging` | `REF:PKG-CARTON` | REF | REF §2 | |
| 13 | `Label` | `CF3018:LBL-IFU-002` | Product | LCM §2.2 | |
| 14 | `LabelRevision` | `CF3018:LBL-IFU-002/REV-A` | Label | LCM §2.3 | Artwork as properties |
| 15 | `LabelConfiguration` | `CF3018:CFG-008` | Product | LCM §2.4 | One explicit variant × market × language × packaging |
| 16 | `DocumentRevision` | `PS-CF3018@B` [DECISION G4] | Build | Manifest | [ADR-EXT] Provenance, hashes, approvals |
| 17 | `GraphBuild` | `<build_id>` | Build | `graph_loader` | [ADR-EXT] One per build |

Modelling choices:

- **No `ParameterValue` node.** The value sits on `HAS_PARAMETER`, as ADR-0003 §5
  and PS §2.4 already state (R2).
- **No `Artwork` node** for now. `artwork_id` and `artwork_revision` are
  properties of `LabelRevision`. Artwork could be promoted to a node later if
  Artwork Verification needs it (R2).
- **No `User`, `Role` or `Gap` nodes.** Users and roles are stored as string
  properties. Gaps live in PostgreSQL (§9).

---

## 3. Relationship catalogue

All relationships are **sourced**: each is stated in a released document and
carries an `evidence_ref`. No derived relationship is stored. "Judgement"
relationships carry a verification block, whose status at release can be
superseded by PostgreSQL reviews (§9.3).

| # | Type | From → To | Class | Declared in | `evidence_ref` example |
|---|---|---|---|---|---|
| 1 | `HAS_VARIANT` | Product → ProductVariant | Structural | PS | `PS-CF3018@B#VAR-CF3018-3.0x18` |
| 2 | `HAS_PARAMETER` | ProductVariant → Parameter | Structural | PS | `PS-CF3018@B#PARAM-STERIL-METHOD/VAL-01` |
| 3 | `HAS_CHANGE` | ECO → ChangeLine | Structural | ECO | `ECO-1042@A#CHG-01` |
| 4 | `PROPOSES_CHANGE_TO` | ChangeLine → Parameter | **Proposal** | ECO | `ECO-1042@A#CHG-01` |
| 5 | `DERIVED_FROM` | LabelElement → Parameter | **Judgement** | LCS | `LCS-CF3018@B#LE-014/DF-02` |
| 6 | `USES_SYMBOL` | LabelElement → Symbol | Structural (follows its parent `DERIVED_FROM` status) | LCS | `LCS-CF3018@B#LE-010/DF-01` |
| 7 | `DEFINES` | RegulatorySource → Requirement | Structural | RTM | `RTM-CF3018@A#REQ-SYN-001` |
| 8 | `APPLIES_IN` | Requirement → Market | Structural | RTM | `RTM-CF3018@A#REQ-SYN-001` |
| 9 | `SATISFIED_BY` | Requirement → LabelElement | **Judgement**, market-scoped | RTM | `RTM-CF3018@A#ROW-001` |
| 10 | `HAS_REVISION` | Label → LabelRevision | Structural | LCM | `LCM-CF3018@A#LBL-CARTON-001/REV-C` |
| 11 | `SUPERSEDES` | LabelRevision → LabelRevision | Structural | LCM | `LCM-CF3018@A#LBL-CARTON-001/REV-C` |
| 12 | `CONTAINS` | LabelRevision → LabelElement | Structural | LCM | `LCM-CF3018@A#LBL-CARTON-001/REV-C` |
| 13 | `CONFIGURES` | LabelConfiguration → ProductVariant | Structural | LCM | `LCM-CF3018@A#CFG-008` |
| 14 | `FOR_MARKET` | LabelConfiguration → Market | Structural | LCM | `LCM-CF3018@A#CFG-008` |
| 15 | `IN_LANGUAGE` | LabelConfiguration → Language | Structural | LCM | `LCM-CF3018@A#CFG-008` |
| 16 | `USES_PACKAGING` | LabelConfiguration → Packaging | Structural | LCM | `LCM-CF3018@A#CFG-008` |
| 17 | `USES_REVISION` | LabelConfiguration → LabelRevision | Structural | LCM | `LCM-CF3018@A#CFG-008` |

**Proposed additions** [ADR-EXT]. Each needs approval.

| # | Type | From → To | Purpose | Evidence | Recommendation |
|---|---|---|---|---|---|
| P1 | `INCLUDES` | GraphBuild → DocumentRevision | Ties a build to its manifest members | Manifest ID | **Add** (R1, R2) |
| P2 | `TRACES_LANGUAGE` | Market → Language (property `product`) | RTM `market_language_scope`, so V-13 can be recomputed in the graph | `RTM-CF3018@A#MKT-EU` (a REF ID used as locator; see G6) | **Add** (R2, R3). R1 prefers to keep it out [DECISION G5] |
| P3 | `DECLARES_IMPACT` | ECO → LabelElement | Declared-vs-computed comparison | None (no locator in ECO §4.4) | **Do not add.** Read from the manifest's parsed ECO (R3). R2 proposed it [DECISION G5] |
| P4 | `ASSESSED_NOT_LABEL_RELEVANT` | DocumentRevision → Parameter | LCS `non_label_parameters` (V-15) | None (no locator) | **Do not add.** Validation-only, in PostgreSQL. R2 proposed it [DECISION G5] |

Rejected: `AFFECTS` or `IMPACTS` (computed impact belongs in runs); `ValidationGap -[:ABOUT]->` edges (no source evidence).

---

## 4. Node property definitions

### 4.1 Common properties (every entity node)

| Property | Type | Required | Meaning |
|---|---|---|---|
| `build_id` | string | yes | Graph version (§1.2) |
| `key` | string | yes | Global key (README §4.1) |
| `local_id` | string | yes | ID as written in the document |
| `declared_in` | string | yes | Document reference, e.g. `LCS-CF3018@B` (provenance; joins to `DocumentRevision`) |
| `evidence_ref` | string | yes | Item reference that defines the node, e.g. `LCS-CF3018@B#LE-014` |
| `synthetic` | boolean | yes | `true` for all demo data (partly closes O-3) |
| `external_refs` | list of strings | no | `"<source_system>\|<source_record_id>"`. Never used as a key (README §4.2) |

Neo4j properties cannot hold maps. Maps (`value_map`, assessment blocks,
approvals) are stored as **JSON strings** with a `_json` suffix, or flattened
into scalar properties (R2).

### 4.2 Per-label properties

| Label | Required | Optional | Versioning and effective-date fields |
|---|---|---|---|
| `Product` | `product_ref`, `name` | `description` | Through `declared_in` |
| `ProductVariant` | `diameter_mm`, `length_mm`, `status` (`ACTIVE`/`INACTIVE`) | `external_refs` | `declared_in` |
| `Parameter` | `name`, `category`, `data_type` | `allowed_values` (list), `unit`, `external_refs` | `declared_in` |
| `ECO` | `title`, `doc_status`, `date_raised`, `requested_by_role`, `requested_by_id`, `effectivity_type`, `content_hash` | `reason_for_change`, `effectivity_date` | `declared_in` = `ECO-1042@A`. No lifecycle state |
| `ChangeLine` | `variant_scope`, `rationale` | — | `declared_in` |
| `LabelElement` | `name`, `element_type`, `translatable` | `master_text`, `data_source`, `no_requirement_json` | `declared_in` |
| `Symbol` | `description`, `confirmation_status` | — | `declared_in` = `REF-LABELOPS@A` |
| `RegulatorySource` | `title`, `source_status` | — | `declared_in` |
| `Requirement` | `text`, `topic`, `requirement_version`, `source_status`, `effective_date` | `assumed_source`, `confirmed_by_role`, `confirmed_by_id`, `confirmed_on` | `requirement_version`, `effective_date` |
| `Market`, `Language`, `Packaging` | `name` | `description` | `declared_in` |
| `Label` | `name`, `document_kind` (`LABEL`/`IFU`), `status` | — | `declared_in` |
| `LabelRevision` | `revision_id`, `status` (`CURRENT`/`SUPERSEDED`), `artwork_id`, `artwork_revision`, `renders_content_of`, `effective_date` | — | `status`, `effective_date`, `SUPERSEDES` chain |
| `LabelConfiguration` | `status` | — | `declared_in` |
| `DocumentRevision` | `doc_ref`, `doc_id`, `revision`, `doc_type`, `status_at_freeze`, `content_hash`, `effective_date`, `owner_role`, `approvals_json` | `supersedes` | Full revision metadata; approval references (`approval_id`, role, approver ID, date) |
| `GraphBuild` | `build_id`, `manifest_id`, `loader_version`, `ruleset_version`, `checksum`, `state` (`LOADING`/`COMPLETE`/`FAILED`), `loaded_at` | — | Graph version record (authoritative copy in PostgreSQL) |

---

## 5. Relationship property definitions

### 5.1 Common properties (every relationship)

| Property | Type | Required | Meaning |
|---|---|---|---|
| `build_id` | string | yes | Graph version |
| `link_uid` | string | yes | `<evidence_ref>\|<TYPE>\|<target key>`: ADR-0003 §4 link identity. Not called `link_id`, which the LCS already uses for `DF-NN` (R2) |
| `evidence_ref` | string | yes | Item reference that states the link |
| `declared_in` | string | yes | Document reference |
| `link_class` | enum | yes | `STRUCTURAL`, `JUDGEMENT`, `PROPOSAL` |

### 5.2 Type-specific properties

| Type | Properties |
|---|---|
| `HAS_PARAMETER` | `value` (native type), `value_type`, `value_id` (`VAL-NN`; evidence locator only). Uniqueness by (variant, parameter), not `value_id`, because `VAL-NN` may be renumbered in a later revision (R2) |
| `PROPOSES_CHANGE_TO` | `old_value`, `new_value`, `variant_scope`, `resolved_variant_keys` (list; D13) |
| `DERIVED_FROM` | `link_key` (`CF3018:LE-014/DF-02`), `derivation_type`, `value_map_json`, verification properties (below) |
| `USES_SYMBOL` | `when_value`, `parent_link_key` |
| `SATISFIED_BY` | `row_key` (`CF3018:ROW-001`), `market` (`REF:MKT-EU`), verification properties |
| `CONTAINS` | `lcs_ref` (the LCS revision the label revision renders) |
| `TRACES_LANGUAGE` (if approved) | `product` (`CF3018`) |

**Verification properties** (judgement links; README §5.2, flattened):

| Property | Required | Notes |
|---|---|---|
| `verif_status_at_release` | always | `VERIFIED`, `UNVERIFIED` or `REJECTED` |
| `verif_origin` | always | `HUMAN`, `AI_SUGGESTED` or `LEGACY_IMPORT` |
| `verif_reviewer_role`, `verif_reviewer_id`, `verif_reviewed_on` | unless `UNVERIFIED` | |
| `verif_rationale` | if `REJECTED` | |
| `verif_suggested_by`, `verif_suggested_on` | if `AI_SUGGESTED` | |

This is the **status at release**, and it is never updated in the graph. The
effective status is applied when the impact run executes (§9.3).

---

## 6. Unique constraints and indexes

Specification only. Nothing is to be created until this design is approved.
Edition support must be verified on the pinned Neo4j version [DECISION G2].

| # | Constraint or index | Target | Community | Enterprise |
|---|---|---|---|---|
| C1 | Composite uniqueness (`build_id`, `key`) | Every node label | Yes (verify) | Yes |
| C2 | Uniqueness (`build_id`, `link_uid`) | Every relationship type | Relationship uniqueness exists from about 5.7 (verify) | Yes |
| C3 | Uniqueness (`build_id`) | `GraphBuild` | Yes | Yes |
| C4 | Property existence (`build_id`, `key`, `declared_in`, `evidence_ref`, `synthetic`) | All nodes and relationships | **No.** Enforced by the loader (Pydantic) plus a post-load audit query | Yes |
| C5 | Node key / relationship key | — | No | Optional |
| C6 | Property type constraints | `value_type`, dates | No | Optional |
| I1 | Range index `LabelRevision.status`, `LabelConfiguration.status` | Filters on `CURRENT` and `ACTIVE` | Yes | Yes |
| I2 | Relationship index on `evidence_ref` | `DERIVED_FROM`, `SATISFIED_BY` | Yes | Yes |
| I3 | Relationship index on `SATISFIED_BY.market` | Per-market lookups | Optional | Optional |
| I4 | Index on `build_id` | All labels (partition filter) | Covered by C1 | Covered by C1 |

`external_refs` is a list and cannot be indexed. If lookup by external ID is
ever needed, model it as `ExternalRef` nodes instead (R2).

---

## 7. Example graph for CF-3018 (one build)

Build `build_id` = `<manifest>/<loader>`, built from the manifest `ECO-1042@A`,
`PS-CF3018@B`, `LCS-CF3018@B`, `RTM-CF3018@A`, `LCM-CF3018@A`, `REF-LABELOPS@A`.

### 7.1 Expected counts (R3; verified by R0 against 01 §5, 03 §5, 04 §5, 05 §5, 06 §4)

Entity nodes (**51**):

| Label | Count | Label | Count | Label | Count |
|---|---|---|---|---|---|
| Product | 1 | LabelElement | 6 | Packaging | 2 |
| ProductVariant | 1 | Symbol | 2 | Label | 6 |
| Parameter | 5 | RegulatorySource | 1 | LabelRevision | 7 |
| ECO | 1 | Requirement | 4 | LabelConfiguration | 9 |
| ChangeLine | 1 | Market | 2 | Language | 3 |

Build metadata nodes: GraphBuild 1, DocumentRevision 6.

Relationships (**128**):

| Type | Count | Type | Count |
|---|---|---|---|
| HAS_VARIANT | 1 | HAS_REVISION | 7 |
| HAS_PARAMETER | 5 | SUPERSEDES | 1 |
| HAS_CHANGE | 1 | CONTAINS | 33 (6 for the superseded `REV-B`) |
| PROPOSES_CHANGE_TO | 1 | CONFIGURES | 9 |
| DERIVED_FROM | 8 | FOR_MARKET | 9 |
| USES_SYMBOL | 2 | IN_LANGUAGE | 9 |
| DEFINES | 4 | USES_PACKAGING | 9 |
| APPLIES_IN | 8 | USES_REVISION | 9 |
| SATISFIED_BY | 12 | | |

If approved, the additions bring: `INCLUDES` 6, `TRACES_LANGUAGE` 3.

### 7.2 Excerpt

```mermaid
flowchart LR
    ECO["ECO ECO-1042"] -- HAS_CHANGE --> CHG["ChangeLine CHG-01"]
    CHG -- "PROPOSES_CHANGE_TO<br/>EO→RADIATION" --> P["Parameter PARAM-STERIL-METHOD"]
    V["Variant 3.0x18"] -- "HAS_PARAMETER<br/>value=EO" --> P
    LE10["LE-010 symbol"] -- "DERIVED_FROM DF-01<br/>VERIFIED" --> P
    LE11["LE-011 statement"] -- "DERIVED_FROM DF-01<br/>VERIFIED" --> P
    LE14["LE-014 storage"] -- "DERIVED_FROM DF-02<br/>UNVERIFIED" --> P
    LE15["LE-015 resterilize"] -- "DERIVED_FROM DF-02<br/>REJECTED" --> P
    LE10 -- "USES_SYMBOL when=RADIATION" --> SYM["SYM-SYN-STERILE-R"]
    R2["LBL-IFU-002/REV-A<br/>CURRENT"] -- CONTAINS --> LE11
    R2 -- CONTAINS --> LE14
    C8["CFG-008"] -- USES_REVISION --> R2
    C8 -- FOR_MARKET --> EU["MKT-EU"]
    C8 -- IN_LANGUAGE --> FR["LANG-fr"]
    C8 -- CONFIGURES --> V
    REQ["REQ-SYN-001"] -- "SATISFIED_BY ROW-002<br/>market=MKT-EU" --> LE11
    REQ -- APPLIES_IN --> EU
```

The design covers each of the cases you asked about:

| Case | How the graph handles it |
|---|---|
| Multiple labels using the same element | `LE-011` is contained in 5 current label revisions |
| Multiple revisions of a label | `LBL-CARTON-001` has `REV-B` (`SUPERSEDED`) and `REV-C` (`CURRENT`), linked by `SUPERSEDES` |
| Multiple markets and languages | 9 configurations, each one explicit (market, language) pair |
| Multiple packaging configurations | `LBL-POUCH-001/REV-B` and the cartons, through `USES_PACKAGING` |

---

## 8. Example ECO-1042 traversal

Path notation only; this is not executable code. All steps are filtered by one
`build_id`, after checking that the build is `COMPLETE` and its checksum matches.

| Step | Pattern | Result for ECO-1042 |
|---|---|---|
| 1 | `(ECO)-[:HAS_CHANGE]->(ChangeLine)-[:PROPOSES_CHANGE_TO]->(Parameter)` | `CHG-01` → `PARAM-STERIL-METHOD`; `resolved_variant_keys` = [`CF3018:VAR-CF3018-3.0x18`] |
| 2 | `(Parameter)<-[d:DERIVED_FROM]-(LabelElement)`. All links are returned, with no status filter in Cypher | `LE-010/DF-01`, `LE-011/DF-01`, `LE-014/DF-02`, `LE-015/DF-02` |
| 3 | Status overlay in Python: the effective status per `evidence_ref` from the PostgreSQL snapshot (§9.3) | No reviews yet, so document status applies: VERIFIED, VERIFIED, UNVERIFIED, REJECTED |
| 4 | Classification (rules from O-4; provisional rules in 05 §6) | `LE-010`, `LE-011` `MUST_CHANGE`; `LE-014` `REVIEW_REQUIRED`; `LE-015/DF-02` excluded |
| 5 | `(LabelElement)<-[:CONTAINS]-(LabelRevision {status:'CURRENT'})` | 6 current revisions (`REV-B` of `LBL-CARTON-001` not traversed) |
| 6 | `(LabelRevision)<-[:USES_REVISION]-(LabelConfiguration {status:'ACTIVE'})-[:CONFIGURES]->(variant in resolved_variant_keys)`, then `FOR_MARKET`, `IN_LANGUAGE`, `USES_PACKAGING` | `CFG-001` to `CFG-009`, markets EU/US, languages en/de/fr |
| 7 | `(LabelElement)<-[s:SATISFIED_BY]-(Requirement)-[:DEFINES]-(RegulatorySource)`, keeping `s.market`, with the status overlay | `REQ-SYN-001` via `ROW-001` to `ROW-004`; `REQ-SYN-004` via `ROW-011`, `ROW-012` (potential scope); `source_status` = `SYNTHETIC_PLACEHOLDER` |
| 8 | Gap join (§9.2): in-scope configuration and revision keys intersected with the manifest's validation gaps | `GAP:V-13:LCM-CF3018@A#CFG-008` → `UNMAPPED_GAP` |
| 9 | New content: `value_map_json` on `LE-011/DF-01`; `USES_SYMBOL {when_value:'RADIATION'}` | "Sterilized using irradiation."; `SYM-SYN-STERILE-R` |
| 10 | Declared vs computed: the manifest's parsed ECO `declared_impacts` (not in graph, P3) | Declared `LE-010`; computed adds `LE-011`, `LE-014` |
| 11 | Write one immutable run record in PostgreSQL (§10) | — |

Expected result: identical to the oracle in `05 §6.3–6.4`. R3 confirmed that
every oracle column can be produced, **given** the additions decided under G5
(`TRACES_LANGUAGE` or a PostgreSQL gap join; `declared_impacts` from the
manifest) and `value_map_json` on `DERIVED_FROM`.

---

## 9. Missing-link handling

### 9.1 Principle

A missing link cannot be a relationship. Absence is detected by rules, never
assumed. No gap is ever dropped silently (CLAUDE.md).

### 9.2 Where gaps live

- **No `Gap` nodes in Neo4j** (R1, R2). A gap edge would have no source evidence.
- The validator writes gaps to PostgreSQL per manifest: `gap_id`
  (e.g. `GAP:V-13:LCM-CF3018@A#CFG-008`), rule, `subject_keys`, severity.
- At run time, the engine intersects the in-scope node keys from the traversal
  with the gap subjects:
  - in scope → `UNMAPPED_GAP` finding;
  - otherwise → listed in the run's validation section.

### 9.3 Effective status and status-dependent gaps [ADR-EXT]

1. At run start, in one REPEATABLE READ transaction, the engine reads the link
   reviews for every judgement-based `evidence_ref` in the build, plus a
   **high-water mark** (the highest review-record ID) (R1).
2. Effective status = the latest review for that `evidence_ref`, otherwise
   `verif_status_at_release` (ADR-0002 §3).
3. The run stores a **status basis** per link: evidence reference, document
   status, review ID or "document", effective status, high-water mark.
4. Coverage rules V-09, V-10, V-11 and V-15 depend on effective status
   (README §5.4). The engine **re-evaluates them with the run's snapshot** and
   records the result next to the gaps found at freeze. A review made after
   freeze can therefore create or close a gap, visibly (R1).
5. **Revision carry-over:** a review of `LCS-CF3018@B#LE-014/DF-02` applies only
   to that revision. Reviews are carried into `@C` only by re-releasing the
   document. This is R1's reading of ADR-0002 [DECISION G7].

---

## 10. PostgreSQL vs Neo4j responsibility matrix

| Data | Neo4j | PostgreSQL |
|---|---|---|
| Entities and ADR-0003 relationships, with document properties | **Yes**, per build | No |
| Verification block at release | **Yes**, relationship properties | No |
| `PROPOSES_CHANGE_TO` with resolved variants | **Yes**, as a proposal | The expanded list is also stored in the run |
| Document revision metadata and approval references | Copy in `DocumentRevision` | **Authoritative** (manifest) |
| Manifests, hashes, statuses at freeze | No | **Yes** |
| Validation output (ERROR/GAP/INFO) | No (recomputed only as a cross-check) | **Yes** |
| Graph build records | `GraphBuild` marker | **Yes, authoritative**, append-only |
| Link reviews, ECO transitions, CCB decisions, finding decisions | **Never** | **Yes**, append-only |
| Impact runs, findings, excluded links, status basis, evidence paths | **Never** | **Yes**, write-once |
| `declared_impacts`, `non_label_parameters` (if G5 as recommended) | No | Parsed manifest content |
| AI suggestions after release; embeddings (pgvector) | No | **Yes** |
| Users and roles | Strings on properties only | Reference data / identity |

Consistency without distributed transactions (R1):

1. PostgreSQL `LOADING` record.
2. Neo4j load. A retry first deletes the partial partition.
3. Checksum written.
4. PostgreSQL `COMPLETE` record.

A reconciler (`PostgresBuildStore.reconcile_build()` + `reconcile_build_with_neo4j()`) repairs any crash between steps 2 and 4 under a disjoint per-build advisory lock (`build_advisory_lock_key`, zero PG locks held during Neo4j I/O):

- **Active `LOADING` protection:** `LOADING` with missing or `LOADING` Neo4j state remains `LOADING` (`ACTIVE_LOADING` → `409`) unless Neo4j explicitly wrote `FAILED` or an explicit `stale_after` threshold has elapsed (no arbitrary timeout is assumed).
- **Availability isolation:** Neo4j connectivity/timeout/auth failures raise `Neo4jUnavailableError` (`503`) and are never treated as missing graphs.
- **Historical `COMPLETE` protection:** Existing `COMPLETE` builds are never downgraded or overwritten; mismatches raise `BuildIntegrityError` (`409`).
- **Safe promotion:** Transitioning `LOADING -> COMPLETE` requires `verify_build()` + manifest projection evidence (`VerifiedBuildEvidence`), never a single `GraphBuild` property alone.
- **Loader-version pinning & strict verification (Scope 3):** `PostgresBuildStore`, `run_impact_assessment()`, and graph read routes (`/candidates`, `/gaps`) enforce exact canonical `LOADER_VERSION` compatibility (`IncompatibleBuildError` → `409`, no fallback to older builds). `verify_build()` + `read_back()` verify `build_id`, `manifest_id`, `loader_version`, `ruleset_version`, `state`, sha256 `checksum`, `node_count`, `rel_count`, target-node `b.build_id` ownership, zero cross-build edges, zero rogue labels/relationship types, and exact `INCLUDES` document targets.
- **FastAPI lifespan, ownership & shutdown draining (Scope 4):** `create_app()` coordinates `UNINIT → READY → CLOSING → CLOSED` via `_LifecycleCoordinator` (`anyio.to_thread.run_sync` in `lifespan`, single-flight initialization with partial rollback on failure, active-request draining before disposing/closing only app-owned `Engine`/`Driver`, deferred post-drain disposal with `AppShutdownTimeoutError` + `ShutdownStatus` + `/health/ready` `shutdown_timed_out` when grace expires with active work, `503` fail-closed on `CLOSING`/`CLOSED`, `/health` liveness vs `/health/ready` readiness, and no automatic `init_schema()`). Scope 5 remains separate.

---

## 11. Graph validation strategy

A repeatable test suite tied to (`manifest_id`, `build_id`), run in the Docker
test profile against throwaway Neo4j and PostgreSQL containers (R3). Expected
values are computed from the parsed manifest, not hard-coded.

| # | Check | Expected for the demo build |
|---|---|---|
| G-01 | Node and relationship counts per label and type match the source rows | §7.1 |
| G-02 | Every relationship's `evidence_ref` parses (README §5.1), is in the manifest, and its locator exists | 100 % |
| G-03 | `link_uid` unique per build | No duplicates |
| G-04 | No orphan entity nodes | None |
| G-05 | Every judgement relationship has `verif_status_at_release`, `verif_origin` and its own locator; `REJECTED` links present, not dropped | 8 `DERIVED_FROM` + 12 `SATISFIED_BY` |
| G-06 | Graph-side recomputation of V-09 to V-15 matches the validator output in PostgreSQL | Exactly `GAP:V-13:LCM-CF3018@A#CFG-008` |
| G-07 | Structural invariants: each `ACTIVE` label has one `CURRENT` revision; the `SUPERSEDES` chain has no cycles; every `ACTIVE` configuration uses a `CURRENT` revision | Pass |
| G-08 | Existence of required properties (replaces C4 on Community) | Pass |
| G-09 | Oracle traversal output equals the checked-in 05 §6 fixture | Equal |
| G-10 | Determinism: load, export, reload, export give byte-identical sorted exports and an identical checksum | Equal |
| G-11 | Safety: no `UNVERIFIED` link ever yields `MUST_CHANGE`; no `REJECTED` link is traversed | Pass |
| G-12 | Partition isolation: queries without `build_id` are refused by the repository layer | Pass |

---

## 12. API integration implications

| Concern | Implication |
|---|---|
| Endpoints (conceptual) | Validate a document set and freeze a manifest; load a graph for a manifest; submit a validated change event (02 §3); get a run and its findings; read-only graph exploration (with `build_id`) |
| Write separation | Only `graph_loader` writes Neo4j. Compliance writes link reviews and Workflow writes transitions and decisions, both to PostgreSQL only. No endpoint lets the engine or AI write decisions (ADR-0002 §7) |
| Reports | Always served from PostgreSQL run records. Historical reports are never recomputed from a live graph |
| Run record | Manifest ID, ECO reference and hash, `SRC-RULES` version, classification-rules version [ADR-EXT], `build_id`, checksum, status high-water mark, resolved variants, findings, excluded links, gaps, validation output, evidence paths, disclaimer |
| Downstream modules | Authoring, Compliance, Translation, Artwork Verification and Workflow consume findings through the reports API. The per-module views are defined in O-4 (MA-17) |
| Every response | Shows `source_status` for requirements, and the README §9 disclaimer verbatim |

### 12.1 Phased implementation (R3; each phase needs approval)

| # | Phase | Depends on | Done when |
|---|---|---|---|
| 0 | Approve this design, then write ADR-0004 "Neo4j graph model" | — | Accepted; ADR-0003 unchanged or formally amended |
| 1 | Impact Engine rules and report contract (O-4) | 0 | Rules reproduce the 05 §6 oracle; rules version fixed |
| 2 | YAML data files (O-1) | O-1, 1 | Six files match the spec tables; synthetic markers |
| 3 | Pydantic models | 2 | All files parse; ID regexes enforced |
| 4 | Validators (all rule families) | 3 | Demo set: 0 ERROR, exactly one GAP (V-13), the LCM-08 INFO; 02 §8 negative cases fail as stated |
| 5 | PostgreSQL manifest, validation, review and run stores (append-only) | 4 | Updates and deletes blocked; hash-mismatch detection |
| 6 | Neo4j constraints and indexes (§6) | 0, G2 | Constraints exist before the first load |
| 7 | Graph loader | 5, 6 | Idempotent; refuses unfrozen or ERROR manifests; checksum |
| 8 | Graph validation suite (§11) | 7 | G-01 to G-12 pass |
| 9 | Impact traversal and classification | 1, 8 | Oracle test passes; mutation tests (a review flips `LE-014/DF-02`; `RADIATION` removed from a `value_map`) |
| 10 | Report API | 9 | Contract tests; disclaimer test; no decision-writing endpoint |

### 12.2 Risks (R1, R3)

| Risk | Mitigation |
|---|---|
| Connectivity read as compliance | Disclaimer enforced by test; `source_status` on every requirement; `SYN` markers |
| Cross-build contamination | Repository layer injects `build_id`; G-12 |
| `UNVERIFIED` promoted to `MUST_CHANGE`, or `REJECTED` traversed | G-11; oracle test |
| Loader non-determinism | Canonical ordering; pinned loader image; G-10 |
| Status race between snapshot and traversal | High-water mark; write-once runs |
| Neo4j/PostgreSQL drift after partial failure | Build-state records, checksum gate, reconciler |
| Community limits (one database, no RBAC, offline dumps) | Acceptable, because the graph can be rebuilt; reconsider if multi-tenant |
| Builds accumulating | Retention policy (G9) |
| Rules not finished (O-4) | Phase 1 is a hard gate; the oracle changes only through a deliberate edit |

---

## 13. Unresolved decisions

**Approved 2026-12-07:** every recommendation in this table was accepted as
written. Follow-up work that remains open:

- **G2:** confirm that composite uniqueness and relationship uniqueness are
  supported on the pinned Neo4j version before phase 6.
- **G6:** add the missing locators in a later source-document revision.
- **G9:** set the value of N (retention days).
- **G13:** done: [ADR-0004](../decisions/ADR-0004-neo4j-graph-model.md).

| # | Decision | Options | Recommendation (approved) | Reviewers |
|---|---|---|---|---|
| G1 | Graph versioning form | (a1) database per manifest (Enterprise); **(a2) `build_id` partition**; (b) cumulative valid-time; (c) rebuild only | (a2) + (c) as the recovery path; extends ADR-0001 §6 | R1, R2, R3 agree (a2/(c)); R2 left the physical form open |
| G2 | Neo4j edition and version | Community or Enterprise; pin a 5.x version | Community; verify composite and relationship uniqueness support on the pinned version | R1, R2 |
| G3 | Keys for Product, ECO and ChangeLine | Product `CF3018` or `CF3018:PRODUCT`; ECO `ECO-1042` (global, as README §4.3) or `CF3018:ECO-1042`; ChangeLine `ECO-1042/CHG-01` | Product `CF3018`; ECO and ChangeLine global, consistent with README §4.3 | R3 (global) vs R2 (product-scoped) **conflict** |
| G4 | `DocumentRevision` key uses `@`, which README §4.1 reserves inside IDs | Allow `doc_ref` as the key (it is a reference, not an ID); or use `PS-CF3018/B` | Allow `doc_ref`, and state the exception in ADR-0004 | R2 |
| G5 | `market_language_scope`, `declared_impacts`, `non_label_parameters` in the graph | Add `TRACES_LANGUAGE`, `DECLARES_IMPACT`, `ASSESSED_NOT_LABEL_RELEVANT`; or keep them in the parsed manifest in PostgreSQL | Add `TRACES_LANGUAGE` only; keep the other two out | R2, R3 for `TRACES_LANGUAGE`; R1 against; R3 against `DECLARES_IMPACT` |
| G6 | Missing evidence locators: `declared_impacts[]`, `non_label_parameters[]`, `market_language_scope` (whose locator is a REF ID) | Add locators to the source-document specs (e.g. `DI-NN`, `NLP-NN`, `MLS-NN`); or accept document-level evidence | Add locators. This needs a source-document revision, which this phase does not do | R2 |
| G7 | Link-review carry-over to a new document revision | Reviews bound to the revisioned `evidence_ref` (no carry-over); or carried over by stable `link_key` | No carry-over; carried only by re-release | R1, R2 |
| G8 | Status overlay and run-time gap re-evaluation | Query-time overlay with high-water mark and re-evaluation of V-09/10/11/15; or freeze-time only | Overlay and re-evaluation (extends ADR-0002 §3 and README §7) | R1, R2 |
| G9 | Retention of old builds | Keep all; keep N most recent plus any pinned; delete after a run completes | Keep builds referenced by open ECOs; delete others after N days (rebuildable) | R1 |
| G10 | Classification-rules version separate from `SRC-RULES` | Separate or combined | Separate (feeds O-4) | R1 |
| G11 | `GraphBuild` and `DocumentRevision` nodes; `INCLUDES` | Add or keep in PostgreSQL only | Add (light, supports provenance and checks) | R1, R2 |
| G12 | Encoding of maps and lists | JSON strings and `"system\|id"` strings; or extra nodes (`ExternalRef`) | JSON strings now; `ExternalRef` nodes only if lookup is needed | R2 |
| G13 | ADR-0004 | Record the approved parts of this design as ADR-0004 "Neo4j graph model" | Yes, after approval | R3 |

Open items carried forward: O-1 (data folder), O-2 (`allowed_values`
vocabulary), O-3 (record-level synthetic flag; partly addressed by `synthetic`
on every node), O-4 (classification rules and report contract).
