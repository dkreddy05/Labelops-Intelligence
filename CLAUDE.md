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
- Accepted ADRs in `docs/decisions/` (ADR-0001 to ADR-0005) are binding.
  ADR-0005 is a temporary deviation (file-based manifests, no PostgreSQL yet).
- Knowledge graph design approved: `docs/architecture/03-knowledge-graph-design.md`
  (decisions G1–G13), recorded in ADR-0004.

**Stage 1 (implemented, awaiting live DB run): synthetic graph data and Neo4j validation** (approved
2026-12-07, decisions S1–S11). Scope: synthetic YAML source documents and
intentional-defect fixtures in `data/synthetic/`; parsing, validation, manifest
freeze, graph loader and read-only graph queries in `backend/`; tests.
Design note: `docs/architecture/04-synthetic-dataset-and-graph-loader.md`.

**Stage 2 (implemented against SQLite/mocked Neo4j, awaiting live Docker DBs): PostgreSQL stores, Impact Engine (`O-4`) & FastAPI layer.**
- Impact Engine specification (`O-4`): `docs/impact-engine/` (`IMPACT-RULES 1.0.0`, `MA-15`, `MA-17`).
- PostgreSQL + `pgvector` stores (`backend/app/db/`, `backend/alembic/`) supersede `ADR-0005`.
- Impact Engine (`backend/app/impact_engine/`) computes deterministic findings (`MUST_CHANGE`, `REVIEW_REQUIRED`, `UNMAPPED_GAP`), never approvals.
- FastAPI service (`backend/app/api/`) serves immutable runs, module views, and human-only review/decision endpoints.
- **Batch 4 Scope 1 & Scope 2 hardening (SQLite + unit-verified; live PG/Docker re-run pending Docker Desktop):**
  - `POST /impact-runs` supports `Idempotency-Key` backed by PostgreSQL operational claims (`impact_run_idempotency`, Alembic `0002`), canonical SHA-256 request hashing, lease fencing, `409` conflict/in-progress semantics, and zero PG locks across Neo4j calls.
  - `reconcile_build()` & `reconcile_build_with_neo4j()` are wired into `POST /graph/builds`, `run_impact_assessment()`, `GET /graph/builds/{build_id}/candidates`, and `GET /graph/builds/{build_id}/gaps`:
    - Per-build PG advisory lock (`build_advisory_lock_key`, disjoint from HWM and ECO locks) + `FOR UPDATE` serialization; zero PG locks held during Neo4j queries.
    - Active `LOADING` builds stay `LOADING` (`ACTIVE_LOADING` / `409`) unless Neo4j explicitly recorded `FAILED` or an explicit caller `stale_after` policy elapsed (no hardcoded arbitrary timeout).
    - Neo4j outages (`ServiceUnavailable`, `SessionExpired`, `AuthError`, timeouts) raise `Neo4jUnavailableError` (`503`) and never count as a missing graph.
    - Historical `COMPLETE` PG builds are never downgraded/overwritten; disagreements raise `BuildIntegrityError` (`409`).
    - `LOADING -> COMPLETE` promotion requires manifest-verified `verify_build()` evidence (`VerifiedBuildEvidence`).
  - **Batch 4 Scope 3 hardening (`LOADER_VERSION` pinning & strict `verify_build` / `read_back`):**
    - `PostgresBuildStore.get_complete_build_for_manifest()` / `get_build_for_manifest_and_loader()` and `run_impact_assessment(..., loader_version=LOADER_VERSION)` select only builds matching canonical `LOADER_VERSION` and `build_id_for(manifest_id, loader_version)`; older/unknown/mismatched versions raise `IncompatibleBuildError` (HTTP `409`) without silently falling back.
    - `verify_build()` + `verify_build_metadata()` validate all `GraphBuild` fields (`build_id`, `manifest_id`, `loader_version`, `ruleset_version`, `state`, sha256 `checksum`, `node_count`, `rel_count`) against Neo4j, PostgreSQL `GraphBuildRow`, and the frozen manifest.
    - `read_back()` enforces target node ownership (`b.build_id = $build_id`), rejects cross-build edges, rogue labels/multi-labels, rogue relationship types, and count mismatches, and verifies exact `INCLUDES` document targets (`manifest.doc_refs`).
    - Runtime endpoints (`/impact-runs`, `/graph/builds`, `/candidates`, `/gaps`) map `IncompatibleBuildError` / `BuildIntegrityError` -> `409`, missing PG build -> `404`, and `Neo4jUnavailableError` -> `503` with historical `COMPLETE` PG rows preserved untouched.
  - **Batch 4 Scope 4 hardening (FastAPI `lifespan`, resource ownership & safe shutdown):**
    - `create_app()` wires `_LifecycleCoordinator` (`UNINIT` -> `READY` -> `CLOSING` -> `CLOSED`), single-flight initialization under `threading.Condition`, partial-startup rollback of created owned resources (`Engine`/`Driver`), active-request draining on shutdown, and non-blocking `lifespan` via `anyio.to_thread.run_sync`.
    - Shutdown grace expiration (`shutdown_grace_seconds`): if active requests or initialization are still in flight when grace expires, `shutdown()` keeps state in `"CLOSING"`, leaves owned resources open for in-flight requests, records `ShutdownStatus(timed_out=True, clean_drain=False, ...)`, logs a warning, exposes `"shutdown_timed_out": true` on `GET /health/ready` (`503`), and raises `AppShutdownTimeoutError`. Owned resources are disposed/closed exactly once via deferred cleanup in `end_request()` / `get_deps()` only after `_active_requests == 0` and initialization completes.
    - Ownership is explicit: externally injected `Engine`/`Driver` default to `owns_db_engine=False` / `owns_neo4j_driver=False` (not closed on shutdown unless explicitly transferred), whereas app-created resources default to owned and are disposed/closed once.
    - Legacy `TestClient(app)` lazy `get_deps()` initialization still works without entering `lifespan`, while `init_schema()` / Alembic migrations are never run automatically at startup.
    - `/health` stays pure liveness (`200 {"status": "ok"}`); `/health/ready` checks readiness (`200`/`503` with `postgres`/`neo4j` status, no secrets/tracebacks), and `CLOSING`/`CLOSED` requests fail closed with `503`.
    - **Known limitations:** Scope 5 (`get_deps()` initialization-locking audit beyond coordinator lifecycle) has not started; live Docker PostgreSQL concurrency re-verification remains blocked while `com.docker.service` requires elevated start.
- Update this section when live Neo4j and PostgreSQL integration suites are verified against Docker.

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
  impact-engine/   # Impact Engine rules & report contract (O-4, MA-15, MA-17)
  source-docs/     # Source document specifications (README + 01–06)
data/synthetic/    # SYNTHETIC — NOT REAL DATA
  source-docs/     # The six released YAML source documents (baseline)
  fixtures/defects/# DEF-01..04 intentional-defect overlays + expected results
  fixtures/impact/ # Impact Engine mutation test specs
  manifests/       # Frozen manifests MAN-<hash>.json (never overwritten; ADR-0005)
  oracle/          # Expected ECO-1042 candidate & impact oracles
backend/
  alembic/         # PostgreSQL + pgvector migrations
  app/source_docs/ # IDs, Pydantic models, YAML reader, validator, manifest freeze
  app/db/          # PostgreSQL + pgvector models, append-only triggers, stores
  app/governance.py# REF actor/RBAC verification and W-05 PS implementation gates
  app/graph_loader/# Projection, checksum, Neo4j schema, build loader
  app/graph_query/ # Read-only, build-scoped queries: gaps, candidate dependencies
  app/impact_engine/# Effective-status overlay, gap re-eval, classifier, service
  app/api/         # FastAPI endpoints & module views
  scripts/         # validate_docs, freeze_manifest, apply_schema, load_graph,
                   # reset_graph, show_candidates
  tests/unit/      # No database needed (default `pytest`)
  tests/integration/ # Neo4j & PostgreSQL tests, `pytest -m "neo4j or postgres"`
docker-compose.yml # neo4j:5.26-community, pgvector:pg16 (dev and `test` profile)
```

Commands (from `backend/`, with `uv`):

| Task | Command |
|---|---|
| Unit tests | `uv run pytest` (Neo4j & Postgres tests are reported as NOT RUN) |
| DB migrations | `uv run alembic upgrade head` and `uv run alembic check` |
| Integration tests | `docker compose up -d neo4j postgres` then `uv run pytest -m "neo4j or postgres"` |
| Lint & typecheck | `uv run ruff check app tests` and `uv run mypy app/db app/impact_engine app/api app/config.py app/governance.py` |
| Validate documents | `uv run python scripts/validate_docs.py [--fixture DEF-0N]` |
| Freeze manifest | `uv run python scripts/freeze_manifest.py` |
| Load graph | `uv run python scripts/load_graph.py ../data/synthetic/manifests/MAN-….json` |
| Reset | `uv run python scripts/reset_graph.py --list / --build <id> / --all` |

Extend this section as code directories are added.

## Development rules

- Python: type hints everywhere and Pydantic for validation of all external input.
- Readable, maintainable, production-quality code; clear separation of concerns.
- Automated tests for important business logic (especially impact
  classification and gap detection).
- Configuration and secrets come from environment variables only. Commit
  `.env.example`, never `.env`.
- Never commit credentials or sensitive data.
- **Prototype Authentication Boundary:** API endpoints validate actor IDs,
  `human_only` roles, user-role memberships, and operation permissions against
  the manifest-pinned `REF-LABELOPS` document, and reject prohibited actors and
  whitespace bypasses (`HTTP 403`). However, client-supplied actor IDs in HTTP
  request bodies are **not cryptographically authenticated** in the current
  prototype; `REF` validation enforces domain/audit governance rules and does
  **not** replace JWT/OIDC/mTLS authentication in production.

## Working instructions for Claude

- Explain the purpose of a change before implementing it.
- Inspect existing files before editing them.
- For major changes, propose an implementation plan and **wait for approval**.
- Do not modify unrelated files.
- Run relevant tests after implementation and report results honestly.
- Explain important code in beginner-friendly language.
- Keep `docs/architecture/` and this file updated when architecture changes.
- Do not create additional agents or subagents unless asked.
