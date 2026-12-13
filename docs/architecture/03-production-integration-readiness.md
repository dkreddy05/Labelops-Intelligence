# 03 — Production Integration Readiness Assessment (Phase G)

> **Assessment Date:** 2026-12-09  
> **Scope:** Phases A–F verification across Docker, PostgreSQL + `pgvector`, Neo4j 5.26, Alembic, Impact Engine, FastAPI, integration tests, and GitHub Actions CI.  
> **Overall Verdict:** **NOT READY for production or live integration sign-off.** Unit and SQLite/mocked-Neo4j contract tests pass (`101 passed`), **0 of 18 live database integration tests passed** (`17` Neo4j errors, `1` PostgreSQL failure), and several production correctness/concurrency/security gaps were identified during code inspection.

---

## 1. Executive Summary

| Dimension | Status | Summary |
|---|---|---|
| Unit & static checks | **PASS (scoped)** | `101 passed, 18 deselected`; `ruff` passed (with Stage 1 `per-file-ignores`); `mypy` passed on `app/db`, `app/impact_engine`, `app/api` (Stage 1 modules excluded). |
| PostgreSQL + `pgvector` live | **FAIL** | Port `5432` is occupied by an unrelated host service (`postgresql-x64-18`); `pytest -m postgres` failed with `FATAL: password authentication failed for user "labelops"`. Docker `pgvector:pg16` has not been started. |
| Neo4j 5.26 live | **ERROR / BLOCKED** | Docker Desktop daemon (`com.docker.service`) is stopped (`dockerDesktopLinuxEngine` pipe missing). All `17` Neo4j integration tests failed at fixture setup (`WinError 10061` on `localhost:7687`). |
| Alembic migrations | **UNVERIFIED / BUG FOUND** | `0001_initial_schema.py` calls `init_schema(bind.engine)` (opening a second engine transaction inside Alembic's open transaction); CI never runs `alembic upgrade head`. |
| Production correctness & concurrency | **GAPS FOUND** | Sequence-gap HWM race under concurrent `link_reviews`, unguarded concurrent ECO transitions, no `POST /impact-runs` idempotency, missing `REF` user/role validation in API, missing `W-05` enforcement, no automatic build reconciler hook. |

---

## 2. Task 1 — Implementation Inventory Inspected

- **Docker & environment:** `docker-compose.yml`, `.env.example`, `.env` (variable names verified; values redacted), `backend/pyproject.toml`, `CLAUDE.md`.
- **Database & migrations:** `backend/app/config.py`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial_schema.py`, `backend/app/db/models.py`, `backend/app/db/engine.py`, `backend/app/db/stores.py`.
- **Neo4j & Impact Engine:** `backend/app/graph_loader/loader.py`, `backend/app/graph_loader/schema.py`, `backend/app/graph_query/repository.py`, `backend/app/graph_query/candidates.py`, `backend/app/graph_query/gaps.py`, `backend/app/impact_engine/{models,overlay,gap_eval,classifier,service}.py`.
- **API, tests & CI:** `backend/app/api/{main,schemas}.py`, `backend/tests/integration/{conftest,test_graph_neo4j,test_postgres,test_impact_e2e}.py`, `backend/tests/unit/{test_db_stores,test_impact_engine,test_api}.py`, `.github/workflows/ci.yml`.

---

## 3. Task 2 — Real Database Readiness Assessment

| Check | Verdict | Observed Evidence & Findings |
|---|---|---|
| **PostgreSQL startup** | **BLOCKED (Port Conflict)** | `docker compose --profile test config --services` validates `postgres` (`pgvector/pgvector:pg16`, `127.0.0.1:5432:5432`) and `postgres-test` (`127.0.0.1:5433:5432`). However, host service `postgresql-x64-18` is already `Running` and listening on `5432`, which blocks Docker `postgres` from binding `5432` and caused `pytest -m postgres` to hit the wrong server. |
| **Alembic migrations** | **NOT RUN (Implementation Risk)** | `backend/alembic/versions/0001_initial_schema.py` calls `init_schema(bind.engine)` instead of executing DDL on `op.get_bind()` (`Connection`). In Alembic online mode (`env.py` opens `context.begin_transaction()`), `init_schema` calls `engine.begin()`, creating a separate connection/transaction outside Alembic's migration transaction (risking lock contention on `CREATE EXTENSION`/`CREATE TRIGGER`). |
| **Append-only triggers** | **Unit-verified on SQLite; Unverified on PostgreSQL** | `ensure_append_only_triggers()` defines PL/pgSQL `labelops_prevent_mutation()` for `10` append-only tables (`manifests`, `manifest_entries`, `validation_reports`, `link_reviews`, `eco_lifecycle`, `ccb_decisions`, `impact_runs`, `impact_findings`, `finding_decisions`, `audit_events`). SQLite triggers pass in `test_db_stores.py`; PostgreSQL triggers have **not** been executed. |
| **Neo4j availability & config** | **NOT RUNNING** | `com.docker.service` is `Stopped`; `docker info` fails on `//./pipe/dockerDesktopLinuxEngine`. Ports `7474`, `7687`, `7688` are not listening. `G2` constraint compatibility on `neo4j:5.26-community` remains unverified. |
| **PG / Neo4j reconciliation** | **Unit-verified; Partial runtime gap** | `PostgresBuildStore.reconcile_build()` correctly repairs `LOADING` PG + `COMPLETE` Neo4j (`test_db_stores.py`). However, **nothing in `api/main.py` or `impact_engine/service.py` invokes `reconcile_build()` automatically**; a crash between Neo4j `COMPLETE` and `build_store.complete_build()` leaves PG stuck in `LOADING`. |
| **`REPEATABLE READ` & High-Water Mark** | **SQLite-tested; Concurrency edge case** | `snapshot_link_reviews()` sets `isolation_level="REPEATABLE READ"` only when `dialect.name == "postgresql"` (correct; SQLite tests cannot exercise MVCC). Under high concurrency on PostgreSQL, `MAX(review_id)` + `WHERE review_id <= hwm` is vulnerable to **PostgreSQL sequence-gap inversion** (an earlier uncommitted transaction holding a lower `review_id` commits after a higher `review_id` committed). |

---

## 4. Task 3 — End-to-End ECO-1042 Workflow Verification

Using **only implemented FastAPI routes** (`backend/app/api/main.py`):

| Step | Workflow Action | Implemented Contract | Verification Status |
|---|---|---|---|
| 1 | Load ECO / start lifecycle | Source files loaded from `data_root/source-docs/`; lifecycle started via `POST /ecos/{eco_ref}/transitions` (`PROPOSED` → `UNDER_IMPACT_ASSESSMENT`) | **Verified (SQLite)** in `test_api.py` (note: no API endpoint uploads new YAML revisions; reads local filesystem `data_root`) |
| 2 | Validate source records | `POST /source-docs/validate` | **Verified** in `test_api.py` (`200`, `valid: true`) |
| 3 | Freeze graph manifest | `POST /manifests/freeze` (`{"frozen_by": "USR-SYN-03"}`) | **Verified (SQLite)** in `test_api.py` (`MAN-ce8cb2aedaa7c8fa`); **not run** on PostgreSQL |
| 4 | Build graph snapshot | `POST /graph/builds` (`{"manifest_id": "MAN-ce8cb2aedaa7c8fa"}`) | **NOT RUN** on live Neo4j or live `POST /graph/builds` (`test_api.py` seeded `PostgresBuildStore` directly and mocked Neo4j) |
| 5 | Run impact analysis | `POST /impact-runs` (`eco_ref`, `eco_content_hash`, `manifest_id`) | **Verified (SQLite + fake Neo4j)** in `test_api.py` (`4` findings: `LE-010`/`LE-011` `MUST_CHANGE`, `LE-014` `REVIEW_REQUIRED`, `GAP:V-13:...` `UNMAPPED_GAP`); **NOT RUN** live (`test_impact_e2e.py` errored) |
| 6 | Retrieve immutable report | `GET /impact-runs/{run_id}` | **Verified (SQLite)** in `test_api.py` (includes `D12` disclaimer) |
| 7 | Retrieve module views | `GET /impact-runs/{run_id}/views/{module}` (`authoring`, `compliance`, `translation`, `artwork`, `workflow`) | **Verified (SQLite)** in `test_api.py` |
| 8 | Record review & decisions | `POST /reviews/links`, `POST /impact-runs/{run_id}/decisions`, `POST /ecos/{eco_ref}/ccb-decisions`, `POST /ecos/{eco_ref}/transitions` | **Verified (SQLite)** in `test_api.py` (`AI` rejected with `403`; `W-02` blocks `APPROVED` with `409` until all findings decided) |
| 9 | Verify audit records | Append-only DB triggers & `finding_decisions` / `ccb_decisions` / `eco_lifecycle` | **Verified on SQLite** (`test_db_stores.py`); **NOT VERIFIED on PostgreSQL** |
| 10 | Historical reproducibility | `GET /impact-runs/{run_id}` after subsequent `POST /reviews/links` (`REJECTED`) | **Verified on SQLite** in `test_api.py` (payload unchanged); **NOT VERIFIED on PostgreSQL** |

---

## 5. Task 4 — Correctness & Concurrency Findings

1. **[HIGH] Unvalidated Human Identity & Roles in API (`backend/app/api/main.py`):**
   - `_reject_non_human_actor()` (`main.py:50-52`) only rejects literal `"AI"`, `"SYSTEM"`, `"IMPACT_ENGINE"`. It does **not** check `reviewer_id`/`reviewer_role`, `decided_by_id`/`decided_by_role`, or `actor_id`/`actor_role` against `REF-LABELOPS` `users[]` and `roles[]` (`V-08`, `W-01`). Any arbitrary string is accepted.
2. **[HIGH] Concurrent ECO Lifecycle & Impact Run Race (`backend/app/db/stores.py`, `impact_engine/service.py`):**
   - `record_eco_transition()` (`stores.py:290-334`) reads `current` state and inserts `EcoLifecycleRow` without row-level/advisory locking (`SELECT ... FOR UPDATE`), allowing concurrent state transitions to race.
   - `run_impact_assessment()` (`service.py:57-98`) checks `eco_state == "UNDER_IMPACT_ASSESSMENT"` before traversing Neo4j and writes `ImpactRunRow` afterward without re-checking or locking the ECO state.
3. **[HIGH] PostgreSQL Sequence-Gap HWM Race (`backend/app/db/stores.py:253-269`):**
   - `snapshot_link_reviews()` computes `hwm = MAX(review_id)` and filters `review_id <= hwm`. Under concurrent PostgreSQL transactions, a transaction with a lower sequence `review_id` that commits *after* a transaction with a higher `review_id` will become visible later even though a prior run already recorded the higher `hwm`.
4. **[MEDIUM] Duplicate Change Event Handling (`backend/app/impact_engine/service.py:87`):**
   - `POST /impact-runs` generates a fresh random `RUN-<hex>` each call (`run_id` is not exposed in `ValidatedChangeEvent`), so duplicate delivery of the same change event creates duplicate `ImpactRun` rows instead of returning or rejecting an idempotent duplicate.
5. **[MEDIUM] Stale Graph Verification & Loader Version Pinning (`backend/app/impact_engine/service.py:68-78`):**
   - `get_complete_build_for_manifest()` returns the latest `COMPLETE` build regardless of `LOADER_VERSION`, and `service.py` checks only `GraphBuild.checksum` in Neo4j rather than calling `verify_build()` (or pinning expected `loader_version`).
6. **[MEDIUM] Missing `W-05` Enforcement & `link_reviews` Pre-checks (`backend/app/db/stores.py`, `api/main.py`):**
   - `W-05` (`APPROVED` → `IMPLEMENTED` requires a new PS revision with `change_history.eco_ref`) is not enforced in `record_eco_transition()`.
   - `create_link_review` does not verify that `evidence_ref` exists in a frozen manifest or that `previous_status` matches current state, and `record_ccb_decision` does not require `eco_state == "UNDER_IMPACT_ASSESSMENT"`.
7. **[MEDIUM] Alembic Transaction & CI Migration Gap (`backend/alembic/versions/0001_initial_schema.py`, `.github/workflows/ci.yml`):**
   - `upgrade()` uses `init_schema(bind.engine)` instead of `op.get_bind()`.
   - `.github/workflows/ci.yml` runs `pytest -m "neo4j or postgres"` (which calls `init_schema()` in tests) and never tests `uv run alembic upgrade head`.
   - `create_app()` (`api/main.py:65-86`) lacks a FastAPI `lifespan` handler to close `neo4j_driver` and `db_engine` on shutdown, and partial injection of `db_engine`/`neo4j_driver`/`data_root` falls back to `Settings.from_env()`.
8. **[LOW] Port `5432` Collision Risk on Developer Hosts (`docker-compose.yml`):**
   - Host services running local PostgreSQL on `5432` (as observed with `postgresql-x64-18` here) collide with `postgres` `"127.0.0.1:5432:5432"`, causing silent auth failures against the wrong server.

---

## 6. Task 5 — Services, Commands, and Actual Test Execution Results

### Required Services & Configuration

- **Required services (`docker-compose.yml`):**
  - `neo4j`: `neo4j:5.26-community` (ports `127.0.0.1:7474:7474`, `127.0.0.1:7687:7687`)
  - `neo4j-test` (profile `test`): `neo4j:5.26-community` (`127.0.0.1:7688:7687`, `tmpfs`)
  - `postgres`: `pgvector/pgvector:pg16` (`127.0.0.1:5432:5432`)
  - `postgres-test` (profile `test`): `pgvector/pgvector:pg16` (`127.0.0.1:5433:5432`, `tmpfs`)
- **Required `.env` variables** (see `.env.example`; never commit `.env` or expose real secrets):
  - `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`
  - `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`
  - `LABELOPS_ALLOW_RESET` (`0` by default)

### Exact Commands

```powershell
# 1. Start Docker Desktop, resolve any host port 5432 conflict, then start services:
docker compose up -d --wait neo4j postgres
# (Or test profile: docker compose --profile test up -d --wait neo4j-test postgres-test)

# 2. Run Alembic migrations (from backend/):
cd backend
uv run alembic upgrade head

# 3. Load baseline Neo4j graph:
uv run python scripts/load_graph.py ../data/synthetic/manifests/MAN-ce8cb2aedaa7c8fa.json

# 4. Execute live integration tests:
uv run pytest -m postgres
uv run pytest -m neo4j
uv run pytest -m "neo4j or postgres"
```

### Actual Executed Results (Observed 2026-12-09)

| Suite | Command | Result | Details |
|---|---|---|---|
| **Unit & API (SQLite / mocked Neo4j)** | `uv run pytest` | **101 passed, 18 deselected** | Ran against SQLite & fake Neo4j driver (`test_api.py`, `test_db_stores.py`, `test_impact_engine.py`, Stage 1 unit tests). Not a substitute for live DB tests. |
| **PostgreSQL live** | `uv run pytest -m postgres --tb=short` | **1 failed, 1 error** (`117 deselected`) | `test_postgres_pgvector_and_append_only` failed (`FATAL: password authentication failed for user "labelops"`) because host `postgresql-x64-18` occupies port `5432` while Docker `postgres` is not running; `test_impact_engine_end_to_end_live_dbs` errored on Neo4j setup. |
| **Neo4j live** | `uv run pytest -m neo4j --tb=short` | **17 errors** (`102 deselected`) | All `16` tests in `test_graph_neo4j.py` + `1` E2E test in `test_impact_e2e.py` errored at `driver` fixture (`[WinError 10061] No connection could be made` to `localhost:7687`; Docker Desktop daemon not running). |
| **End-to-End live (Neo4j + Postgres)** | `test_impact_engine_end_to_end_live_dbs` | **ERROR (Not executed)** | Blocked at `driver` fixture because Neo4j is unreachable. |

---

## 7. Remediation Plan (Awaiting Approval Before Any Changes)

1. **Unblock Live Integration Environment:**
   - Start Docker Desktop; use non-conflicting host port (e.g. `5434:5432` or `postgres-test` on `5433` when host Postgres occupies `5432`) and run `alembic upgrade head` + `pytest -m "neo4j or postgres"`.
2. **Fix Alembic Migration Transaction Handling (`0001_initial_schema.py` + `ci.yml`):**
   - Execute schema/trigger DDL directly on `op.get_bind()` rather than `bind.engine`, and add `uv run alembic upgrade head` to `.github/workflows/ci.yml`.
3. **Harden Concurrency, HWM, and Lifecycle Gates (`stores.py`, `service.py`, `main.py`):**
   - Serialize `record_eco_transition()` per `eco_ref` (advisory lock / transaction locking), re-verify `UNDER_IMPACT_ASSESSMENT` before committing `ImpactRun`, and prevent sequence-gap HWM inversion (serialize `link_reviews` inserts or lock table/use snapshot `pg_current_snapshot()`).
   - Add idempotency key / duplicate-event protection on `POST /impact-runs`.
   - Enforce `W-05` (`APPROVED` → `IMPLEMENTED`) and validate human `actor_id`/`actor_role` against `REF` users/roles in API handlers.
   - Invoke `reconcile_build()` in build/startup checks and add FastAPI `lifespan` resource cleanup.
