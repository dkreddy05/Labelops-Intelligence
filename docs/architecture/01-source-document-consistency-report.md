# 01 — Source Document Consistency Report

> **Scope:** read-only audit of `CLAUDE.md` and `docs/source-docs/` (README and
> documents 01–05) at commit `70081dc`. No source document was modified.
> All product data and requirements audited here are **synthetic**. Nothing in
> this report is a regulatory determination.

| Item | Value |
|---|---|
| Date | 2026-12-07 |
| Baseline | commit `70081dc` |
| Status | Proposed. Awaiting human review. |

**Reviewers**

| Code | Reviewer | Focus |
|---|---|---|
| R0 | Main session | Cross-document consistency audit, consolidation |
| R1 | `ecc:architect` | Architecture, module boundaries, data flow, integration |
| R2 | `ecc:type-design-analyzer` | Entities, IDs, fields, relationships, references |
| R3 | `ecc:planner` | Missing requirements, risks, decisions, sequencing |

**Finding types**

- **CONFIRMED:** a demonstrable defect or contradiction in the text.
- **RECOMMENDATION:** an improvement. Nothing in the current text is wrong.
- **ASSUMPTION:** depends on an intent the documents do not state, so a human has to confirm it.

---

## 1. Executive summary

The five documents are **internally consistent at the data level**:

- Every demo ID used in tables, YAML examples and the expected-impact oracle
  (`LE-010`–`LE-015`, `REQ-SYN-001`–`004`, `ROW-001`–`012`, six `LBL-` items,
  five `PARAM-` IDs, `MKT-EU`/`MKT-US`) resolves to a definition.
- No duplicate IDs were found.
- Three reviewers (R0, R2, R3) independently confirmed that the
  ECO-1042 oracle in `05 §6` matches the data in documents 01–05.

The problems are **structural**. The documents describe a single, static
snapshot well. They do not yet say how that snapshot changes over time, or how
an impact run stays reproducible while it does:

- Superseding a document revision invalidates every downstream document (CR-02).
- Workflow and verification state is stored inside immutable document revisions (CR-03).
- Label revisions are not modelled (CR-04).
- Impact runs cannot be pinned to an exact input set (CR-01).

| Severity | Count |
|---|---|
| Critical | 4 |
| Major | 17 |
| Minor | 16 |

**Recommendation:** do not create YAML data files or code yet. First settle the
13 human decisions in §10. Then revise the documents and write three ADRs
(§11, phases A–C).

---

## 2. Critical findings

### CR-01 — Impact runs cannot be pinned to an exact, immutable input set
- **Severity:** Critical | **Type:** CONFIRMED | **Reviewers:** R0, R1, R3
- **Source:**
  - `02 §1` ("event carries only `ECO-1042@A`; the engine reads everything else from the documents")
  - README `V-04` (DRAFT ECO allowed)
  - `05 §6.3` ("graph and ruleset versions (recorded by the engine)")
  - `CLAUDE.md` "Immutable impact runs"
- **Explanation:** The run's inputs are not fixed:
  - Nothing states which LCS, RTM or LCM revisions a run uses.
  - The ECO under evaluation is `DRAFT`/`IN_REVIEW` and can still be edited, so `ECO-1042@A` may mean different content at different times.
  - "Graph version" and "ruleset version" are required but never defined.
  - The validation rules (V-, PS-, ECO-, LCS-, RTM-, LCM-) carry no version.
- **Correction:** In an ADR, define:
  - a **baseline-set manifest**: the list of document revisions plus content hashes;
  - the ECO content hash taken when the event is emitted;
  - identifiers for the graph version and the ruleset version;
  - the impact-run record (inputs, manifest, validation output, findings, excluded links, timestamp).

### CR-02 — Superseding a revision invalidates the downstream document set
- **Severity:** Critical | **Type:** CONFIRMED | **Reviewers:** R0, R1, R3
- **Source:**
  - README `V-04` ("Evidence references point to `RELEASED` revisions")
  - `01 §6` step 4 and `PS-07` (revision B becomes `SUPERSEDED`)
  - `LCS-01`, `RTM-01`, `LCM-01`
- **Explanation:** When ECO-1042 is implemented and `PS-CF3018@C` is released,
  `LCS@B`, `RTM@A` and `LCM@A` still reference `PS-CF3018@B`. `V-04` then
  rejects the whole set, and historical runs can no longer be re-validated.
- **Correction:**
  - Validate a pinned manifest against the statuses that held when it was frozen.
  - Define a revision-cascade policy, for example a "pending alignment" GAP until the downstream documents are re-released.

### CR-03 — Mutable workflow and verification state lives inside immutable document revisions
- **Severity:** Critical | **Type:** CONFIRMED | **Reviewers:** R0, R1 (Major), R3 (Major)
- **Source:**
  - `02 §3.1` `eco_state`, `02 §3.5` `state_history`, rules `ECO-08`/`ECO-09`
  - `03 §5` LE-014 (`UNVERIFIED`, `origin: AI_SUGGESTED`) inside `RELEASED` `LCS@B`
  - README §5 verification block
  - `CLAUDE.md` "Separate stores"
- **Explanation:** Every ECO state transition, and every human decision on a
  link, needs either a silent edit of a released revision or a new revision.
  A new revision then triggers CR-02. The documents also do not say whether the
  release approvals on `LCS@B` cover the AI-suggested link inside it.
- **Correction:** Decide (ADR) whether these decisions are document content or
  audit records in PostgreSQL that point at immutable links. The recommended
  option, an **assumption needing approval**, is PostgreSQL, owned by
  Workflow. Also state that releasing a document does not verify the
  judgement-based links inside it.
- **Severity note:** rated Critical (not Major) because the choice shapes the
  graph/transactional boundary before any code is written.

### CR-04 — Label, label revision and label configuration are not modelled
- **Severity:** Critical | **Type:** CONFIRMED | **Reviewers:** R0, R1 (Major), R2
- **Source:**
  - `05 §2.2` `label_items[]` (`label_id`, `artwork_ref`, `elements`)
  - `LCM-04`
  - `CLAUDE.md` Impact Engine step 3 ("revisions")
- **Explanation:** One LCM row combines three different things: the label, its
  current revision, and its configuration (variant × market × language). The
  only revision data is a string suffix (`ART-SYN-0101@C`), which:
  - looks like an evidence reference but is not one (README §5);
  - has no history;
  - does not record which LCS revision it renders.

  The Impact Engine therefore cannot "identify affected revisions", and
  Artwork Verification has nothing to compare against.
- **Correction:** Separate **Label**, **LabelRevision** (with its elements and
  artwork reference) and **LabelConfiguration** (variant, market, language,
  packaging → label revision). Split `artwork_ref` into `artwork_id` and
  `artwork_revision`. A human must decide which store owns artwork history (D5).

---

## 3. Major findings

| ID | Type | Source (document / field / rule) | Explanation | Recommended correction | Reviewers |
|---|---|---|---|---|---|
| MA-01 | CONFIRMED | README `V-04` vs `02 §6` (header `IN_REVIEW`, "allowed by V-04") | V-04 allows only `DRAFT` for the ECO under evaluation, so a validator built from it rejects the demo ECO | Reword V-04 to "`DRAFT` or `IN_REVIEW`" | R2, R3 |
| MA-02 | CONFIRMED | README §6 "one file per document"; `01 §1` `PS-CF3018.yaml`; `02 §7` (negative test uses `PS@A`) | One file per document cannot hold superseded revisions that V-03, the negative tests and reproducibility need | One file per revision (e.g. `PS-CF3018@B.yaml`), or explicitly use git history as the revision store (D6) | R0, R3 |
| MA-03 | CONFIRMED | README §3 `MODIFIES`; `ECO-10` ("CCB approvals in the header"); README §6 `approvals`; `02 §2` diagram | A proposed change is not clearly separated from an approved one. `MODIFIES` reads as already applied, and `ECO-10` mixes up document-release approvals with change authorization. Nothing requires a completed impact run, with every finding decided by a human, before `APPROVED` | Rename to `PROPOSES_CHANGE_TO` (D2). Keep CCB decisions as separate records. Gate approval on a linked impact run with human decisions on every finding (D9) | R0, R1 |
| MA-04 | CONFIRMED | `01 §2.3` `value`, `applies_to`; `PS-03`; `02 §3.3` `variants`, `ECO-07`, `V-06` | One `value` per parameter makes per-variant values impossible, because a second entry with the same `param_id` breaks PS-03. The meaning of `[ALL]` changes as variants are added, and it mixes a keyword into an ID list | Model values per variant, or as `{variants, value}` groups. Expand `[ALL]` to explicit IDs at load time and record the resolved list in the run | R0, R2 (Critical; lowered because the demo has one variant) |
| MA-05 | CONFIRMED | `03 §3` (`LCS-CF3018@B#LE-014` evidences two links); `05 §3` (one row evidences "all its links"); `01 §3` | A single locator backs several relationships. For LE-015, the VERIFIED link and the REJECTED link share one locator, so the evidence cannot tell them apart | Give each judgement-based link its own ID or sub-locator (e.g. `#LE-014/DF-02`) | R0, R2 |
| MA-06 | CONFIRMED | README §3 table (`APPLIES_IN` evidence "RTM matrix row"; `SATISFIED_BY` without market) vs `04 §2.4`, `04 §3` (`#REQ-SYN-001`) | In the RTM, `SATISFIED_BY` is scoped per market, but the README model drops the market. The `APPLIES_IN` evidence locator in README contradicts `04 §3` | Make the market (and row ID) part of `SATISFIED_BY`. Correct the `APPLIES_IN` locator to the requirement entry | R0, R1 |
| MA-07 | CONFIRMED | README §3 diagram (no Product node; `PARAM -BELONGS_TO-> VAR`) | Product → ProductVariant is never declared, and the variant–parameter link is reversed relative to the target model | Add `HAS_VARIANT`. Decide the direction and name of the variant–parameter link (D2) | R0, R2 |
| MA-08 | CONFIRMED | `04 §2.3` `assumed_source` (free text); `05 §2.2` `label_type` (`CARTON`, `POUCH`, `IFU`); `03 §2.2` `value_map` (`SYM-SYN-*`); `04 §2.2` `markets[]` | RegulatorySource, Packaging, Symbol, Market and Language are not entities: <ul><li>`label_type` mixes packaging levels with a document kind (IFU).</li><li>Symbol IDs have no registry.</li><li>Markets exist only in the RTM, and languages exist nowhere.</li></ul> | Add small reference lists with owners: RegulatorySource (placeholder only, no real sources invented), Packaging, Symbol, Market, Language. Split `label_type` into packaging level and document kind (D3, D4) | R0, R1, R2 |
| MA-09 | CONFIRMED | `05 §2.2` `markets`, `languages`; `LCM-05`; `V-13` | (market, language) pairs are implied as a cross product of two lists, so a label valid for (EU, de) and (US, en) only cannot be expressed | Store explicit `coverage: [{market, language}]` pairs, or document the cross-product rule | R2 |
| MA-10 | CONFIRMED | README §4 vs `V-02`, `RTM-02`; `ROW-`, `ART-SYN-`, `SYM-SYN-`, `DHF-SYN-` | V-02 requires IDs to match §4 patterns, but §4 has no pattern for these four kinds, so a validator would reject the RTM | Add regex patterns for every ID kind to README §4 | R0, R1, R2 |
| MA-11 | RECOMMENDATION | README §4; `PS-03`, `LCS-02`, `RTM-02`, `LCM-02`; `01 §2.3` `source_record` | IDs are unique only within one document (`LE-010`, `ROW-001`, `LBL-IFU-001`, `CHG-01`), so they collide across products. Internal entity IDs are not separated from source-system record IDs. It is also unclear whether `LE-014` in revision B and in revision C is the same entity | Define a globally unique internal key (e.g. product-scoped). Add structured `source_system` + `source_record_id` fields. State that entity identity is independent of revision (D1) | R0 (Critical; lowered for the single-product demo), R1, R2 |
| MA-12 | CONFIRMED | `LCM-01` only; `ECO-02`, `LCS-01` | No rule checks that the ECO baseline, `LCS.product_spec` and `LCM.sources.product_spec` all point to the same PS revision | Add a cross-document revision-alignment rule | R0, R1 |
| MA-13 | CONFIRMED | README §5 (status table says "named human role", but only `reviewer_role` is stored; `origin` requiredness not stated); README §6 `approvals`; `supersedes` | Provenance is weak: <ul><li>Approvals have no record ID.</li><li>Reviewers are recorded by role, not identity.</li><li>AI suggestions record no model, version or date.</li><li>Documents have no content hash.</li><li>`supersedes` is a bare letter, not a reference.</li><li>`change_history` has no ECO-reference field, although README §6 lists one.</li></ul> | Add approval reference IDs, `reviewer_id` (synthetic), `suggested_by`/`suggested_on` for `AI_SUGGESTED`, a required `origin`, a content hash, `supersedes` as a reference, and `change_history.eco_ref` | R0, R2 |
| MA-14 | CONFIRMED | `V-11`, `V-15`, `RTM-06`; `03 §5` V-15 coverage table ("LE-014 unverified, LE-015 rejected") | It is unclear whether `UNVERIFIED` or `REJECTED` links count as coverage. Under V-15 a parameter linked only by REJECTED links could look "accounted for". V-11 and RTM-06 differ on REJECTED rows | Define "coverage" once, e.g. at least one non-`REJECTED` link (D11) | R2 (Critical; parts not confirmed, see §12) |
| MA-15 | CONFIRMED | `05 §6` (rules deferred to `docs/impact-engine/`); README §5 ("Used for `MUST_CHANGE`"); `03 §2.3` `INDIRECT`; `05 §5` vs `§6.2` | Classification has gaps: <ul><li>A VERIFIED `INDIRECT` link would become `MUST_CHANGE`.</li><li>No outcome is defined for an UNVERIFIED trace row on an in-scope element, or for a missing `value_map` entry during a run.</li><li>The rule that turns a validation gap into a finding is only implied.</li><li>Market scope has two sources (`APPLIES_IN`, `FOR_MARKET`).</li><li>The subject and ID of an `UNMAPPED_GAP` finding are undefined.</li></ul> | Write a versioned classification-rules spec covering every (status × derivation type) combination, the gap-to-finding rule, and the gap subject format. Update the oracle deliberately (D10) | R1, R2, R3 |
| MA-16 | RECOMMENDATION | README §5, §8; `05 §6.2` (`MUST_CHANGE`; "no RTM coverage"); `04 §2.2` `languages_in_scope` | Findings could be read as regulatory determinations or proof of non-compliance. `MUST_CHANGE` on an unapproved ECO reads as an obligation. `languages_in_scope` could be mistaken for a legal language requirement | Fixed report disclaimer: findings depend on ECO approval and are traceability results, not regulatory or compliance determinations. Show `SYNTHETIC_PLACEHOLDER` on every finding. Call the event "validated (not approved)" (D12) | R0, R1, R2, R3 |
| MA-17 | RECOMMENDATION | `CLAUDE.md` Impact Engine step 8; `05 §6.3`; `03 §6`; `LCM-08` | No contract defines what Authoring, Compliance, Translation, Artwork Verification and Workflow receive, or whether the engine or Authoring produces the new content | Define a versioned impact-report contract with one read-only view per module. State that the engine reports targets and Authoring renders content | R1, R3 |

---

## 4. Minor findings

| ID | Type | Source | Explanation | Recommended correction | Reviewers |
|---|---|---|---|---|---|
| MI-01 | CONFIRMED | README §4 (`CF-3018` vs `PS-CF3018`, `VAR-CF3018-…`) | The product ref and the token used inside IDs differ, and no derivation rule is written down | Document the rule (strip hyphen) and give a regex (D1) | R0, R2 |
| MI-02 | CONFIRMED | README §4 example `ECO-1042#CHG-01`; document-level references `PS-CF3018@B`, `ECO-1042@A` | The example omits the revision. The grammar in §5 does not say a locator is optional | Fix the example. Define two reference forms: `doc@rev` and `doc@rev#locator` | R0, R2 |
| MI-03 | CONFIRMED | README §4 example `REQ-SYN-007` | The example ID does not exist in the RTM | Use `REQ-SYN-001` | R0 |
| MI-04 | CONFIRMED | `05 §2.2` (`elements` are evidence references; `variants`, `markets`, `languages` are bare IDs); field names `parameter`/`param_id`/`element`/`elements`/`element_ref` | Reference styles and field names are inconsistent | One naming convention, and one rule for bare ID vs reference | R0, R2 |
| MI-05 | CONFIRMED | `V-12`/`V-13`/`V-14` vs `LCM-05`/`06`/`07`; PS `ACTIVE`/`DISCONTINUED` vs LCM `ACTIVE`/`OBSOLETE` | The README rules lack the `ACTIVE` qualifier that the per-document rules add, so V-14 would flag a discontinued variant. The two status enums use different terms | One qualifier per rule in the README, and aligned status enums | R0, R2 |
| MI-06 | CONFIRMED | `LCM-08` severity "—"; `ECO-11` (a runtime event rule in a validation table) | The severity scheme has an undeclared third value, and the validation and event concerns are mixed | Add an `INFO` severity. Move ECO-11 into the event contract | R0, R1, R2 |
| MI-07 | CONFIRMED | `01 §1` "Engineering lead" vs YAML "Engineering Lead"; "Labeling Specialist", "Regulatory Affairs Specialist", "Change Control Board Chair" appear in no role list | V-08 and ECO-10 cannot check roles that have no defined vocabulary | Add a controlled role vocabulary | R2, R3 |
| MI-08 | CONFIRMED | `01 §5` and README §8 describe LE-014 as an "IFU" statement, but it is also on both cartons; `04 §6` ("joins the scope") vs `05 §6.2` (lists REQ-SYN-004) | Wording is inconsistent | Correct the wording. Describe REQ-SYN-004 as "potential scope" | R2, R3 |
| MI-09 | CONFIRMED | `05 §6.2` (`CARTON-001`, `IFU-002`, `0301@D`) | The oracle uses shorthand, not full IDs | Use full IDs, because the oracle becomes a test fixture | R2 |
| MI-10 | CONFIRMED | `02 §3.4` `declared_impacts` (`element_ref` optional) | The declared-vs-computed comparison in `05 §6.3` cannot be done by a rule on free text | Require `element_ref`/`label_ref`, or present the comparison for a human to make | R2, R3 |
| MI-11 | CONFIRMED | `03 §5` LE-012/LE-015 (`TEXT` + `CONDITIONAL`); `03 §6` ("Sterilized using RADIATION.") | Text elements have no per-value content mapping, and the enum code is rendered as-is | Allow a text `value_map`, or a display map owned by Authoring | R0, R3 |
| MI-12 | CONFIRMED | `03 §5` LE-013 `data_source` ("manufacture date + shelf life") | The manufacture date is not modelled in any document | Mark it as lot/production data outside the source documents | R0 |
| MI-13 | CONFIRMED | `02 §3.1` `eco_number` = `doc_id`; `01 §2.1` `product_ref` = header; `04 §2.4` | Duplicated fields need equality rules to stay in sync. Nothing prevents duplicate (requirement, market, element) trace rows | Derive the duplicated fields. Add a uniqueness rule for trace rows | R2 |
| MI-14 | RECOMMENDATION | `04 §2.3` | Requirements have no version, effective date or `source_ref` for a `CONFIRMED` source | Add the fields. Use `assumed_source` for placeholders only | R2 |
| MI-15 | RECOMMENDATION | README §4 `VAR-…-3.0x18`, `LBL-<type>-<NNN>` | Variant IDs encode attributes and label IDs encode a type that could be reclassified | Keep with a regex, or use opaque IDs (D1) | R2 |
| MI-16 | RECOMMENDATION | README §6 (synthetic flag at document level only); `02 §3.1` `target_effectivity` (free text) | No record-level synthetic marker exists for when synthetic and real data are mixed. Effectivity is not structured | Add a record-level flag later. Structure effectivity | R0 |

---

## 5. Duplicate or inconsistent IDs

**No duplicate IDs found** (R0, R2). The inconsistencies:

| ID / form | Where | Issue | Finding |
|---|---|---|---|
| `CF-3018` vs `CF3018` | README §4, all docs | Two forms of the product token, with no rule | MI-01 |
| `ECO-1042#CHG-01` vs `ECO-1042@A#CHG-01` | README §4 vs `02 §4`, `05 §6.1` | Revision missing in the example | MI-02 |
| `REQ-SYN-007` | README §4 | Example of a non-existent record | MI-03 |
| `CARTON-001`, `IFU-002`, `0301@D` | `05 §6.2` | Shorthand IDs | MI-09 |
| `eco_number` / `doc_id` | `02 §3.1` | The same value in two fields | MI-13 |
| Role names | `01 §1`, headers, verification blocks | Inconsistent capitalisation and undefined roles | MI-07 |
| `LE-010`, `ROW-001`, `LBL-IFU-001`, `CHG-01` | All docs | Unique only within one document | MA-11 |

---

## 6. Broken references

None of the demo references are broken. All of the following are *latent*: they
would fail validation or resolution once implemented.

| Reference | Where | Problem | Finding |
|---|---|---|---|
| `ART-SYN-0101@C` … `ART-SYN-0303@B` | `05 §2.2`, §5 | Looks like an evidence reference but is not one of the five documents. No ID pattern and no owner | CR-04, MA-10 |
| `SYM-SYN-STERILE-EO`, `SYM-SYN-STERILE-R` | `03 §2.2`, §5 | No registry and no §4 pattern | MA-08, MA-10 |
| `DHF-SYN-0007` | `01 §2.3` | Free-text pointer to no document | MA-10, MA-11 |
| `ROW-001` … `ROW-012` | `04 §5` | Not in §4, although RTM-02 requires §4 patterns | MA-10 |
| `ECO-1042#CHG-01` | README §4 | Missing revision | MI-02 |
| `PS-CF3018@A` | `02 §7` negative test | Cannot be stored under "one file per document" | MA-02 |
| `{PARAM-…}` placeholders | `03 §2.2`, `LCS-04` | Bare IDs with no revision inside text | MI-04 |
| (`MKT-EU`, `LANG-fr`) | `05 §5` `LBL-IFU-002` | Not in RTM coverage. This is intentional (the planned gap), but no `LANG-fr` entity exists | MA-08 |
| Manufacture date | `03 §5` LE-013 | Not defined anywhere | MI-12 |

---

## 7. Missing fields

| Document | Entity | Missing field(s) | Finding |
|---|---|---|---|
| All | Header | Content hash; owner role (it is only in prose); `supersedes` as a reference; `change_history.eco_ref` | MA-13 |
| All | `approvals` | Approval record ID; approver ID (synthetic) | MA-13 |
| All | `verification` | Link ID; `reviewer_id`; `suggested_by`/`suggested_on` for `AI_SUGGESTED`; `origin` marked required | MA-05, MA-13 |
| All | Entities | `source_system` + `source_record_id` | MA-11 |
| — (impact run) | Run record | Baseline manifest, graph version, ruleset version, ECO hash | CR-01 |
| 01 PS | Parameter | Per-variant value | MA-04 |
| 02 ECO | Change decision | CCB decision record ID and date, separate from document approvals; linked impact-run ID | MA-03 |
| 02 ECO | `declared_impacts` | `element_ref`/`label_ref` required | MI-10 |
| 03 LCS | Text element | Text `value_map` for `CONDITIONAL` text | MI-11 |
| 04 RTM | Requirement | `source_ref` (RegulatorySource), `requirement_version`, effective date | MA-08, MI-14 |
| 05 LCM | Label | Label revision history; `artwork_id` + `artwork_revision`; packaging ID; explicit (market, language) pairs | CR-04, MA-08, MA-09 |

---

## 8. Relationship inconsistencies

Comparison with the target relationship list:

| Target relationship | Current state | Current name / form | Finding |
|---|---|---|---|
| Product → ProductVariant | Implicit | `variants[]` nested in the PS; no named relationship | MA-07 |
| ProductVariant → Parameter | **Reversed** | `BELONGS_TO` (Parameter → Variant), from `applies_to` | MA-07 |
| ECO → Parameter | Present, but named as if applied | `MODIFIES` | MA-03 |
| Label → LabelRevision | **Missing** | Only the `@C` suffix of `artwork_ref` | CR-04 |
| LabelRevision → LabelElement | Partial | `CONTAINS` from a label row; no revision | CR-04 |
| RegulatorySource → Requirement | **Missing** | Free-text `assumed_source` | MA-08 |
| Requirement → LabelElement | Present, but loses market scope in README | `SATISFIED_BY` (per market in the RTM) | MA-06 |
| ProductVariant → LabelConfiguration | **Reversed / merged** | `FOR_VARIANT` (Label → Variant); no configuration entity | CR-04 |
| LabelConfiguration → Market | Merged into label | `FOR_MARKET` | CR-04, MA-09 |
| LabelConfiguration → Language | Merged into label; no Language entity | `IN_LANGUAGE` | CR-04, MA-08, MA-09 |
| LabelConfiguration → Packaging | **Missing** | Mixed `label_type` enum | MA-08 |
| LabelConfiguration → LabelRevision | **Missing** | — | CR-04 |
| (extra) LabelElement → Parameter | Present | `DERIVED_FROM`; locator not unique per link | MA-05 |
| (extra) Requirement → Market | Present | `APPLIES_IN`; README locator contradicts `04 §3` | MA-06 |

### Recommended canonical names (naming only; no schema; human approval required, D2)

| Relationship | Direction | Declared in |
|---|---|---|
| `HAS_VARIANT` | Product → ProductVariant | PS |
| `HAS_PARAMETER` (with the per-variant value) | ProductVariant → Parameter | PS |
| `PROPOSES_CHANGE_TO` | ChangeLine → Parameter | ECO |
| `DERIVED_FROM` | LabelElement → Parameter | LCS |
| `DEFINES` | RegulatorySource → Requirement | RTM |
| `APPLIES_IN` | Requirement → Market | RTM |
| `SATISFIED_BY` (market-scoped) | Requirement → LabelElement | RTM |
| `HAS_REVISION` / `SUPERSEDES` | Label → LabelRevision / LabelRevision → LabelRevision | LCM or artwork store (D5) |
| `CONTAINS` | LabelRevision → LabelElement | LCM |
| `USES_SYMBOL` | LabelElement → Symbol (per value) | LCS |
| `CONFIGURES` | LabelConfiguration → ProductVariant | LCM |
| `FOR_MARKET`, `IN_LANGUAGE`, `USES_PACKAGING`, `USES_REVISION` | LabelConfiguration → Market / Language / Packaging / LabelRevision | LCM |

Every relationship carries `evidence_ref`, a unique link ID, and (where it is
judgement-based) a verification block.

---

## 9. Architecture risks

| Risk | Consequence if not addressed | Findings |
|---|---|---|
| Non-reproducible impact runs | Breaks the "immutable impact run" principle, so past decisions cannot be explained | CR-01, CR-02 |
| Two sources of truth for ECO state and verification decisions | YAML and PostgreSQL diverge, and the audit trail becomes ambiguous | CR-03 |
| Graph merge collisions once a second product is added | Silent wrong traceability | MA-11 |
| Over-scoping or under-scoping by the classification rules | Unnecessary label rework, or missed changes | MA-14, MA-15 |
| Misreading findings as regulatory conclusions | Contradicts "Humans authorize"; risk of treating placeholders as real | MA-16 |
| Downstream modules built against an undefined contract | Rework across five modules | MA-17, CR-04 |
| ECO approval without a completed impact assessment | Labels released without known impact | MA-03 |

---

## 10. Unresolved human decisions

| # | Decision | Options | Suggested owner | Findings |
|---|---|---|---|---|
| D1 | Internal ID scheme and product token | Product-scoped keys, or global opaque IDs; `CF3018` rule; source-record fields | Architect | MA-11, MI-01, MI-15 |
| D2 | Canonical relationship names and directions | Adopt the §8 proposal, or amend it | Architect + Labeling lead | MA-03, MA-07 |
| D3 | Reference entities | Which of Market, Language (with regional codes?), Packaging and Symbol become entities, and which document owns each | Architect + Labeling | MA-08 |
| D4 | RegulatorySource | Placeholder source entity now, or free text for the demo | Regulatory Affairs | MA-08 |
| D5 | Label revision and artwork history ownership | LCM revisions, or the Artwork Verification store | Architect + Labeling | CR-04 |
| D6 | Revision storage | One file per revision, or git history | Tech lead | MA-02 |
| D7 | Store for ECO state and verification decisions | Document revisions, or PostgreSQL audit records | Architect + Quality | CR-03 |
| D8 | Baseline manifest, graph and ruleset versioning; V-04 policy for historical revisions | Content hash / semantic version / git SHA; pinned-manifest validation | Architect | CR-01, CR-02, MA-01 |
| D9 | Gate ECO approval on a linked impact run with human decisions on every finding | Yes / No | Quality + Workflow owner | MA-03 |
| D10 | Classification rules (INDIRECT, unverified trace rows, gap-to-finding, market scope, gap subject) | To be specified in `docs/impact-engine/` | Labeling + Regulatory Affairs, with the engine lead | MA-15 |
| D11 | Definition of "coverage" for UNVERIFIED/REJECTED links | At least one non-REJECTED link, or VERIFIED only | Regulatory Affairs | MA-14 |
| D12 | Finding names and the report disclaimer wording | Keep `MUST_CHANGE`, or rename (e.g. `CHANGE_INDICATED`) | Regulatory Affairs + product owner | MA-16 |
| D13 | Per-variant parameter values and `[ALL]` handling | Per-variant entries, or value groups; expand at load | Engineering + Architect | MA-04 |

Already open in the documents: data file location (`01 §1`), `allowed_values`
vocabulary (`01 §7`), display wording (`03 §6`).

---

## 11. Recommended next development phase

The Impact Engine and the YAML data files stay **on hold** until phases A–C are done.

| Phase | Work | Depends on | Done when |
|---|---|---|---|
| A | Decide D1–D13 | — | Each decision is recorded in `docs/source-docs/README.md` §10 with date and owner |
| B | Write ADRs in `docs/decisions/`: revision storage and baseline manifest (D6, D8); store for human decisions and ECO state (D7); ID scheme (D1) | A | ADRs approved |
| C | Revise README and docs 01–05 for all CR/MA/MI findings; re-check the oracle with full IDs | A, B | No open CR/MA findings; oracle re-verified |
| D | Impact Engine rules spec and report contract in `docs/impact-engine/` (classification rules, gap-to-finding rule, disclaimer, module views, oracle as a fixture) | C | Every status × derivation type combination has a defined outcome; approved |
| E | Synthetic YAML data files + negative fixtures | C | Files match the specifications exactly; all carry the synthetic marker |
| F | Pydantic models → validators → graph loader → impact-run store → Impact Engine | D, E | Defined in a separate plan, presented for approval before starting |

---

## 12. Reviewer claims adjusted during consolidation

| Claim | Adjustment | Reason |
|---|---|---|
| R2 F16 "rules cannot be satisfied together" (Critical) | Partly kept as MA-14 (Major) | The V-11/V-15/RTM-06 ambiguity is confirmed. Not confirmed: V-09 vs required `derived_from` (the list may legitimately be empty), and LCM-03 vs V-12 (they check different things) |
| R2 F9 per-variant values (Critical) | MA-04 (Major) | Confirmed, but the demo has a single variant, so nothing fails today |
| R2 F6 evidence grammar (Critical) | Split into CR-04, MA-05, MI-02 | Different root causes |
| R2 F21 oracle | Only MI-09 kept | R2 itself confirms the oracle matches the data |
| R0 C4 ID scoping (Critical) | MA-11 (Major) | Latent in a single-product demo |
| R1/R3 mutable state (Major) | CR-03 (Critical) | It decides the graph/transactional boundary before any code |
