"""Neo4j constraints and indexes (design §6, ADR-0004 §1–2).

Every statement uses ``IF NOT EXISTS``, so applying the schema is repeatable.

- C1: (build_id, key) unique for every node label.
- C2: (build_id, link_uid) unique for every relationship type
  (relationship uniqueness constraints need Neo4j 5.7 or later).
- C3: build_id unique on GraphBuild.
- I1–I3: lookup indexes.

Property-existence and type constraints are Enterprise-only; the loader
enforces required properties instead (Pydantic models + projection), and the
integration tests check them after loading (G-08).
"""

from __future__ import annotations

from typing import Any

from neo4j import Driver

from app.graph_loader.projection import NODE_LABELS, REL_TYPES


def _snake(name: str) -> str:
    return "".join(f"_{c.lower()}" if c.isupper() else c for c in name).lstrip("_").lower()


def schema_statements() -> list[str]:
    statements = [
        f"CREATE CONSTRAINT c1_{_snake(label)}_build_key IF NOT EXISTS "
        f"FOR (n:{label}) REQUIRE (n.build_id, n.key) IS UNIQUE"
        for label in NODE_LABELS
    ]
    statements += [
        f"CREATE CONSTRAINT c2_{rel_type.lower()}_build_link IF NOT EXISTS "
        f"FOR ()-[r:{rel_type}]-() REQUIRE (r.build_id, r.link_uid) IS UNIQUE"
        for rel_type in REL_TYPES
    ]
    statements += [
        "CREATE CONSTRAINT c3_graph_build_id IF NOT EXISTS FOR (b:GraphBuild) REQUIRE b.build_id IS UNIQUE",
        "CREATE INDEX i1_label_revision_status IF NOT EXISTS FOR (n:LabelRevision) ON (n.build_id, n.status)",
        "CREATE INDEX i1_label_configuration_status IF NOT EXISTS FOR (n:LabelConfiguration) ON (n.build_id, n.status)",
        "CREATE INDEX i2_derived_from_evidence IF NOT EXISTS FOR ()-[r:DERIVED_FROM]-() ON (r.evidence_ref)",
        "CREATE INDEX i2_satisfied_by_evidence IF NOT EXISTS FOR ()-[r:SATISFIED_BY]-() ON (r.evidence_ref)",
        "CREATE INDEX i3_satisfied_by_market IF NOT EXISTS FOR ()-[r:SATISFIED_BY]-() ON (r.market)",
    ]
    return statements


def apply_schema(driver: Driver, database: str) -> list[str]:
    statements = schema_statements()
    for statement in statements:
        driver.execute_query(statement, database_=database)
    driver.execute_query("CALL db.awaitIndexes(60)", database_=database)
    return statements


def list_constraints(driver: Driver, database: str) -> list[dict[str, Any]]:
    records, _, _ = driver.execute_query(
        "SHOW CONSTRAINTS YIELD name, type, entityType, labelsOrTypes, properties "
        "RETURN name, type, entityType, labelsOrTypes, properties ORDER BY name",
        database_=database,
    )
    return [r.data() for r in records]


def list_indexes(driver: Driver, database: str) -> list[dict[str, Any]]:
    records, _, _ = driver.execute_query(
        "SHOW INDEXES YIELD name, type, entityType, labelsOrTypes, properties, state "
        "RETURN name, type, entityType, labelsOrTypes, properties, state ORDER BY name",
        database_=database,
    )
    return [r.data() for r in records]
