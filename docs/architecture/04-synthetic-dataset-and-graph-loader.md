# 04 — Synthetic dataset, validation and Neo4j graph loader (Stage 1)

> SYNTHETIC — NOT REAL DATA. All records are illustrative prototypes.

Status: implemented 2026-12-07 under approved decisions S1–S11.
Binding inputs: `03-knowledge-graph-design.md` (G1–G13), ADR-0001…ADR-0005.

This stage produces **candidate dependencies**, never impact decisions. There is
no classification (`MUST_CHANGE` / `REVIEW_REQUIRED` / `UNMAPPED_GAP`), no
impact run and no approval anywhere in this code. That is open item O-4.

## 1. Pipeline

```
YAML files ──read──▶ Pydantic models ──validate──▶ ValidationReport
  (data/synthetic/      (app/source_docs/models.py)   (rules.py, SRC-RULES 1.0.0)
   source-docs)                                            │ no ERROR
                                                           ▼
                                          freeze ──▶ manifests/MAN-<hash>.json
                                                           │
                         load_build: re-hash, re-validate, project, checksum
                                                           ▼
                        Neo4j build partition  build_id = MAN-…/0.1.0
                                                           │
                     GraphRepository (read-only, $build_id required, COMPLETE only)
                                ├── gaps.find_gaps        (V-10..V-14 by absence)
                                └── candidates.find_candidates (ECO → elements → revisions → configs)
```

Beginner summary: each step checks the previous one. Files are parsed strictly,
cross-checked, then "frozen" under a name computed from their content. The
loader re-checks the content hashes, writes the graph, reads it back and
compares a checksum. Queries can only read, and only from one complete build.

## 2. Module map

| Module | Responsibility |
|---|---|
| `app/source_docs/ids.py` | ID patterns, global keys (`CF3018:LE-014`, `REF:MKT-EU`), `EvidenceRef`, `link_uid` |
| `app/source_docs/models.py` | Frozen, `extra="forbid"` Pydantic models for the six documents; single-document rules (e.g. V-08) |
| `app/source_docs/reader.py` | YAML reading (duplicate keys rejected), overlays, one-document-per-type check |
| `app/source_docs/validation/` | Cross-document rules, gap rules V-10..V-15, report model |
| `app/source_docs/manifest.py` | Freeze, immutable write, hash-verified load (ADR-0005) |
| `app/graph_loader/projection.py` | Documents → node/relationship specs (pure Python) |
| `app/graph_loader/checksum.py` | Content checksum (excludes `build_id`, `GraphBuild`, `INCLUDES`) |
| `app/graph_loader/schema.py` | Constraints and indexes, `IF NOT EXISTS` |
| `app/graph_loader/loader.py` | Build lifecycle LOADING → COMPLETE / FAILED, MERGE writes, read-back verification |
| `app/graph_query/` | Read-only repository, gap queries, candidate traversal |
| `app/config.py` | Settings from environment variables (optional local `.env`) |

## 3. Key decisions as implemented

- **Build partitions.** Every node and relationship carries `build_id`.
  Uniqueness is (build_id, key) for nodes and (build_id, link_uid) for
  relationships. A COMPLETE build is never written again; reloading it verifies
  the checksum and returns `ALREADY_COMPLETE`. A LOADING/FAILED build is deleted
  and reloaded.
- **Relationship writes never create nodes.** Endpoints are `MATCH`-ed; each
  batch's written count must equal its size, otherwise the load fails.
- **Allow-listed labels and types.** Cypher cannot take labels as parameters, so
  the loader only interpolates names from `NODE_LABELS` / `REL_TYPES`.
- **Statuses at release** (`verif_status_at_release`, `status_basis: DOCUMENT`).
  `REJECTED` links stay in the graph for traceability but are never traversed
  and never count as coverage; they are listed as `excluded_links`.
- **Gaps are computed, not stored.** A missing link has no evidence, so it
  cannot be a relationship. Graph gap queries and the validator produce the
  same `GAP:<rule>:<subject>` IDs and are compared in tests (V-15 is
  validator-only because non-label parameters are not projected, G5).
- **Neo4j property limits.** Maps are stored as `*_json` strings; external
  references as `"system|id"` strings.

## 4. Build size (baseline)

58 nodes (57 projected + 1 `GraphBuild`) and 137 relationships (131 projected
including 3 `TRACES_LANGUAGE`, + 6 `INCLUDES`). Checksum
`sha256:cfee6678…` (deterministic).

## 5. Test results (actual, 2026-12-07)

Environment: Python 3.12, pydantic 2.14.4, neo4j driver 5.28.8, pytest 8.4.2.

| Suite | Command | Result |
|---|---|---|
| Unit (no database) | `uv run pytest` | **89 passed**, 16 deselected |
| Neo4j integration (tests 1–10, refusals, DEF-01) | `uv run pytest -m neo4j` | **NOT RUN** — 16 tests. Docker is not available in this WSL environment; with no server the suite fails on connection (verified), it does not skip |

Not yet executed against a real database: the Cypher in `schema.py`,
`loader.py`, `gaps.py`, `candidates.py`, and the reset script. The oracle used
by test 10 has been cross-checked in pure Python against the projection
(`tests/unit/test_oracle.py`).

## 6. Setup and reset

1. Enable Docker Desktop WSL integration for this distribution.
2. `cp .env.example .env` and set a local `NEO4J_PASSWORD` (`.env` is git-ignored).
3. `docker compose up -d neo4j` (ports bound to 127.0.0.1 only).
4. From `backend/`:
   `uv run python scripts/load_graph.py ../data/synthetic/manifests/MAN-ce8cb2aedaa7c8fa.json`
5. `uv run python scripts/show_candidates.py ../data/synthetic/manifests/MAN-ce8cb2aedaa7c8fa.json`
6. `uv run pytest -m neo4j`

Reset: `reset_graph.py --build <build_id>` deletes one build.
`reset_graph.py --all [--drop-schema]` is refused unless
`LABELOPS_ALLOW_RESET=1` **and** `NEO4J_URI` points at localhost.

## 7. Deferred

- Rules V-09, V-18 (beyond one-revision-per-set), LCS-04/05, W-rules.
- PostgreSQL manifests, link reviews and impact runs (ADR-0005 ends at phase 5).
- Impact Engine classification and report contract (O-4) — next stage.
