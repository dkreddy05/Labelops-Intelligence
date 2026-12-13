"""End-to-end Neo4j + PostgreSQL Impact Engine integration test."""

from __future__ import annotations

import json
import uuid

import pytest
from neo4j import Driver

from app.config import Settings
from app.db.engine import create_db_engine, init_schema
from app.db.stores import PostgresAuditStore, PostgresBuildStore, PostgresManifestStore
from app.graph_loader.loader import load_build
from app.impact_engine.models import DISCLAIMER, ValidatedChangeEvent
from app.impact_engine.service import run_impact_assessment
from tests.support import DATA_ROOT, ORACLE, frozen

IMPACT_ORACLE = ORACLE.parent / "eco-1042-impact.json"


@pytest.mark.neo4j
@pytest.mark.postgres
def test_impact_engine_end_to_end_live_dbs(driver: Driver, database: str, loader_version: str) -> None:
    settings = Settings.from_env()
    db_engine = create_db_engine(settings.require_database_url())
    init_schema(db_engine)

    manifest, report = frozen()
    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    build_store = PostgresBuildStore(db_engine)
    load_build(
        driver,
        manifest,
        DATA_ROOT,
        database=database,
        loader_version=loader_version,
        build_store=build_store,
    )

    audit = PostgresAuditStore(db_engine)
    if audit.current_eco_state("ECO-1042@A") is None:
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="PROPOSED",
            actor_id="USR-SYN-07",
            actor_role="MANUFACTURING_ENGINEER",
            rationale="Integration test ECO",
        )
    if audit.current_eco_state("ECO-1042@A") == "PROPOSED":
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="UNDER_IMPACT_ASSESSMENT",
            actor_id="USR-SYN-03",
            actor_role="LABELING_LEAD",
            rationale="Start impact assessment",
        )

    event = ValidatedChangeEvent(
        eco_ref=manifest.entry("ECO").doc_ref,
        eco_content_hash=manifest.entry("ECO").sha256,
        manifest_id=manifest.manifest_id,
    )
    run = run_impact_assessment(
        event=event,
        db_engine=db_engine,
        neo4j_driver=driver,
        data_root=DATA_ROOT,
        neo4j_database=database,
        loader_version=loader_version,
        run_id=f"RUN-e2e-{uuid.uuid4().hex[:8]}",
    )
    oracle = json.loads(IMPACT_ORACLE.read_text(encoding="utf-8"))
    assert run.disclaimer == DISCLAIMER
    assert [(f.classification, f.subject_key) for f in run.findings] == [
        (f["classification"], f["subject_key"]) for f in oracle["findings"]
    ]
