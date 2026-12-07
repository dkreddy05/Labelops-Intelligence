# LabelOps Intelligence — Project Instructions

Tata Elxsi TELIPORT Season 4. A production-oriented system for working out how
product changes affect medical device labels, with full traceability.

## Current stage

**Stage 0: Source document design — specifications revised after the audit.**
The synthetic, traceable source documents are specified in `docs/source-docs/`:

1. Product Specification
2. Engineering Change Order (ECO)
3. Label Content Specification
4. Regulatory Traceability Matrix
5. Label Configuration Matrix
6. Reference Data (shared markets, languages, packaging, symbols, roles)

- Audit: `docs/architecture/01-source-document-consistency-report.md`; resolution:
  `docs/architecture/02-consistency-report-resolution.md`.
- Accepted ADRs in `docs/decisions/` (ADR-0001 to ADR-0003) are binding.
- Knowledge graph design approved: `docs/architecture/03-knowledge-graph-design.md`
  (decisions G1–G13). Its ADR extensions are pending ADR-0004.
- Next: ADR-0004 (Neo4j graph model), then Impact Engine classification rules
  and report contract in `docs/impact-engine/` (open item O-4), then the
  synthetic YAML data files.
- Do NOT implement the Impact Engine or any application code yet.
- Update this section when the stage changes.

## Synthetic data notice

All demo records are **illustrative prototypes, not real manufacturer data**.
Primary demo case:

| Field | Value |
|---|---|
| Product | CardioFlow Coronary Stent |
| Product reference | CF-3018 |
| Variant | 3.0 mm × 18 mm |
| Change | ECO-1042 |
| Parameter | Sterilization method |
| Old → New | EO → Radiation |

- Every synthetic document and dataset must carry a visible "SYNTHETIC — NOT REAL DATA" marker.
- Never invent regulatory requirements or present them as real. If a requirement
  is needed for the demo, label it as a synthetic placeholder and state its
  assumed source.
- Never claim that synthetic records describe a real product, company or regulation.

## Core principles (non-negotiable)

- **CODE decides scope.** Deterministic graph traversal and rules decide what is
  impacted. AI does not.
- **AI assists.** AI may draft, summarize, extract or suggest. Its output is
  always marked as AI-generated and unverified until a human reviews it.
- **Humans authorize.** AI must never independently approve or release labels.
- **Traceable evidence.** Every graph relationship must reference its source
  evidence (document ID, revision, section/row).
- **No silent gaps.** Missing or unverified relationships must be surfaced
  (e.g. as `UNMAPPED_GAP`), never ignored or defaulted away.
- **Immutable impact runs.** Each run records its inputs, the graph version, the
  ruleset version, its outputs and a timestamp, and is never modified afterwards.
- **Separate stores.** Graph data lives in Neo4j. Transactional and audit data
  lives in PostgreSQL.

## Architecture

| Concern | Technology |
|---|---|
| Frontend | React |
| Backend / API | Python + FastAPI |
| Knowledge graph | Neo4j |
| Transactions & audit | PostgreSQL |
| Vector search | pgvector (in PostgreSQL) |
| AI / OCR | Python, LLMs, Tesseract |
| Artwork verification | OpenCV |
| Deployment | Docker |

- Modular monolith: clear module boundaries, **no premature microservices**.
- Do not add Rust, Spring Boot or any new infrastructure without an approved
  architecture decision record in `docs/decisions/`.

### Modules

Impact Engine (first development focus), Authoring, Compliance, Translation,
Artwork Verification, Workflow.

### Impact Engine responsibilities (for later stages)

1. Receive validated product change events.
2. Traverse the Neo4j knowledge graph.
3. Identify affected label elements, revisions, requirements, markets and languages.
4. Collect evidence and dependency paths.
5. Detect missing or unverified relationships.
6. Classify findings: `MUST_CHANGE`, `REVIEW_REQUIRED`, `UNMAPPED_GAP`.
7. Generate an explainable impact report.
8. Provide results to Authoring, Compliance, Translation, Artwork Verification
   and Workflow.

## Repository layout

```
docs/
  architecture/    # Architecture docs, audit report, its resolution, graph design
  decisions/       # Architecture Decision Records (ADR-NNNN-title.md)
  impact-engine/   # Impact Engine design (next phase)
  source-docs/     # Source document specifications (README + 01–06)
```

Extend this section as code directories are added.

## Development rules

- Python: type hints everywhere and Pydantic for validation of all external input.
- Readable, maintainable, production-quality code; clear separation of concerns.
- Automated tests for important business logic (especially impact
  classification and gap detection).
- Configuration and secrets come from environment variables only. Commit
  `.env.example`, never `.env`.
- Never commit credentials or sensitive data.

## Working instructions for Claude

- Explain the purpose of a change before implementing it.
- Inspect existing files before editing them.
- For major changes, propose an implementation plan and **wait for approval**.
- Do not modify unrelated files.
- Run relevant tests after implementation and report results honestly.
- Explain important code in beginner-friendly language.
- Keep `docs/architecture/` and this file updated when architecture changes.
- Do not create additional agents or subagents unless asked.
