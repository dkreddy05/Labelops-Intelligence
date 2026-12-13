# LabelOps Intelligence

> **SYNTHETIC — NOT REAL DATA.** All source documents, engineering change orders (`ECO-1042@A`), products (`CardioFlow Coronary Stent` / `CF-3018`), and outputs in this repository are illustrative synthetic prototypes for development and demonstration only — never real medical-device, clinical, or production regulatory data.

A modular monolith for deterministic medical-device labeling impact assessment with traceable evidence, explicit governance gates, and dual-store separation:

- **Backend (`backend/`):** Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL + `pgvector` (system of record & immutable audit/impact history), and Neo4j (read-optimized knowledge graph).
- **Frontend (`frontend/`):** React, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query, and Axios.
- **Synthetic Dataset & Oracles (`data/synthetic/`):** Source YAML documents, defect fixtures, frozen manifests, and expected impact oracles.
- **Documentation & Graph Artifacts (`docs/`, `graphify-out/`):** Architecture specs, ADRs, Impact Engine rules, and Graphify structural report (`graphify-out/GRAPH_REPORT.md`, `graphify-out/graph.html`).

---

## Prerequisites

- **Docker Desktop** (for [docker-compose.yml](docker-compose.yml): `neo4j:5.26-community`, `pgvector/pgvector:pg16`)
- **Python 3.12+** with [`uv`](https://docs.astral.sh/uv/) (for `backend/`)
- **Node.js 22 LTS** with `npm` (for `frontend/`)

### Environment Configuration

Copy `.env.example` to `.env` at the repository root and set development credentials (never commit `.env`):

```bash
cp .env.example .env
```

---

## Running the Prototype Locally

### First-Time Dependency & Schema Setup

FastAPI intentionally **never** runs schema migrations automatically at startup. Before your first run on a clean database:

```bash
# Start both database containers if using Docker for PostgreSQL as well
docker compose up -d --wait postgres neo4j

# Install backend deps and initialize PostgreSQL + Neo4j schemas
cd backend
uv sync
uv run alembic upgrade head
uv run python scripts/apply_schema.py

# Install frontend deps
cd ../frontend
npm install
```

*(If you run PostgreSQL locally outside Docker, ensure `DATABASE_URL` / `POSTGRES_*` in `.env` match it and `alembic upgrade head` has been applied.)*

---

### Step 1 — Start Docker Desktop & Neo4j

Open Docker Desktop and wait until its engine is running, then run from the repository root:

```powershell
docker compose up -d --wait neo4j
docker compose ps
```

*(If you also host PostgreSQL in Docker, include `postgres`: `docker compose up -d --wait postgres neo4j`.)*  
Do not reset volumes or delete containers/data if you want to preserve existing graph builds, manifests, or audit records.

### Step 2 — Start the Backend

Open a new terminal from the repository root:

```bash
cd backend
uv run uvicorn app.api.main:create_app --factory --host 127.0.0.1 --port 8000
```

Keep this terminal running.

### Step 3 — Start the Frontend

Open another terminal from the repository root:

```bash
cd frontend
npm run dev
```

Open the Impact Engine workspace in your browser:

- http://127.0.0.1:5173/impact-engine

*(Vite proxies `/api/*` requests to `http://127.0.0.1:8000/*`.)*

### Step 4 — Run the Impact Engine Workflow

Use the interface in this order:

1. Select actor `USR-SYN-03` with role `LABELING_LEAD`.
2. **Validate Source Documents**.
3. **Freeze Manifest**.
4. **Build Knowledge Graph**.
5. **Transition ECO to `PROPOSED`**.
6. **Transition ECO to `UNDER_IMPACT_ASSESSMENT`**.
7. **Execute Impact Run**.
8. **Inspect the generated report** (findings, classifications, excluded links, reconciliation, and D12 disclaimer).

These ECO transitions are explicit governance operations, not a workaround for the lifecycle rules.

---

## Prototype Boundaries

- **Authentication:** Actor selection in the UI is an **in-memory prototype attribution control** validated against the manifest-pinned `REF-LABELOPS` document (actor IDs, roles, and `human_only` checks), not cryptographic authentication (no JWT/OIDC/mTLS).
- **Session History:** Executed run history in the UI is stored in React memory for the current session only (no `localStorage`/`sessionStorage` persistence); individual runs remain retrievable by `run_id`.
- **Module Scope:** **Impact Engine** is the active end-to-end workspace; `Authoring`, `Compliance`, `Translation`, `Artwork Verification`, and `Workflow` are typed route placeholders.

---

## Verification & Checks

### Backend (from `backend/`)

```bash
# Unit suite (PostgreSQL and Neo4j integration tests deselected by default)
uv run pytest

# Live PostgreSQL + Neo4j integration suite (requires running DBs + .env)
uv run pytest -m "neo4j or postgres"

# Lint and type checks
uv run ruff check app tests
uv run mypy app/db app/impact_engine app/api app/config.py app/governance.py
```

### Frontend (from `frontend/`)

```bash
npm run typecheck
npm run lint
npm run test
npm run build
```
