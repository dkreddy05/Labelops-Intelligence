# ADR-0003 — Entity identity, ID scheme and relationship naming

| Item | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-07 |
| Decisions | D1, D2, D3, D4, D5 (`docs/source-docs/README.md` §11) |
| Resolves | CR-04, MA-05, MA-06, MA-07, MA-08, MA-10, MA-11, MI-01 in [the consistency report](../architecture/01-source-document-consistency-report.md) |

## Context

The audit found that:

- IDs were unique only within one document, so a second product would collide
  in the graph;
- internal IDs were not separated from source-system record IDs;
- it was unclear whether an entity keeps its identity across revisions;
- one evidence locator could back several links;
- several target relationships were missing, reversed or merged
  (Product → Variant, Label → LabelRevision, RegulatorySource → Requirement,
  LabelConfiguration);
- markets, languages, packaging, symbols and roles had no single definition.

## Decision

1. **Global keys.** The graph key is `<scope>:<local ID>`:
   - product-scoped entities: `CF3018:LE-014`;
   - reference data: `REF:MKT-EU`;
   - nested IDs keep their path: `CF3018:LE-014/DF-02`.

   The product token is the product reference with hyphens removed. The
   characters `@ # :` are reserved.
2. **Identity is independent of revision.** `CF3018:LE-014` is the same entity
   in every LCS revision. Evidence references (`doc@rev#locator`) carry the revision.
3. **Source-system IDs** go in `external_refs: [{source_system,
   source_record_id}]` and are never used as keys.
4. **Unique link identity.** A link is identified by (evidence reference,
   relationship type, target). Judgement-based links (`DERIVED_FROM`,
   `SATISFIED_BY`) also have their own locator (`LE-NNN/DF-NN`, `ROW-NNN`), so a
   review decision (ADR-0002) targets exactly one link.
5. **Relationship names and directions** are fixed as follows.

   | Relationship | From → To |
   |---|---|
   | `HAS_VARIANT` | Product → ProductVariant |
   | `HAS_PARAMETER` (with `value`) | ProductVariant → Parameter |
   | `HAS_CHANGE` | ECO → ChangeLine |
   | `PROPOSES_CHANGE_TO` | ChangeLine → Parameter (replaces `MODIFIES`; a proposal, never a fact) |
   | `DERIVED_FROM` | LabelElement → Parameter |
   | `USES_SYMBOL` (with `when_value`) | LabelElement → Symbol |
   | `DEFINES` | RegulatorySource → Requirement |
   | `APPLIES_IN` | Requirement → Market |
   | `SATISFIED_BY` (with `market`) | Requirement → LabelElement |
   | `HAS_REVISION` | Label → LabelRevision |
   | `SUPERSEDES` | LabelRevision → LabelRevision |
   | `CONTAINS` | LabelRevision → LabelElement |
   | `CONFIGURES` | LabelConfiguration → ProductVariant |
   | `FOR_MARKET`, `IN_LANGUAGE`, `USES_PACKAGING`, `USES_REVISION` | LabelConfiguration → Market / Language / Packaging / LabelRevision |

   `HAS_CHANGE` was added to the list proposed in the report, so that change
   lines have an explicit owner.
6. **Label model (D5).** Label, LabelRevision (history kept in the LCM) and
   LabelConfiguration (one explicit variant × market × language × packaging
   combination) are separate entities. Artwork is referenced by `artwork_id`
   plus `artwork_revision`, never by an evidence reference.
7. **Reference data (D3, D4).** A sixth source document, `REF-LABELOPS`, defines
   markets, languages (optional region), packaging, symbols, regulatory sources,
   roles and synthetic users. Regulatory sources are placeholder-only
   (`SRC-SYN-`). No real regulation or standard is named.

This ADR fixes names and identity only. It is **not** the Neo4j schema, which
will be designed in a later phase.

## Consequences

- Adding a second product cannot collide with CF-3018 data.
- An entity's history across revisions can be followed by its stable key.
- Downstream modules can address a specific label revision and configuration.
- The relationship list is larger, but each relationship has one meaning and
  one evidence source.

## Alternatives considered

| Alternative | Why not chosen |
|---|---|
| Opaque global IDs (UUIDs) everywhere | Unreadable in documents and reviews; product scoping is sufficient |
| Revision in the identity (`LE-014@B`) | Breaks history and makes every revision a new entity |
| Keep markets in the RTM only | The LCM would depend on the RTM for vocabulary; languages would have no definition |
