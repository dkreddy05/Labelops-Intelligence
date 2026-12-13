"""Unit and mutation tests for the Impact Engine (O-4, IMPACT-RULES 1.0.0)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.engine import create_db_engine, init_schema
from app.db.models import ImpactFindingRow, ImpactRunRow
from app.db.stores import (
    BuildFailedError,
    BuildInProgressError,
    IdempotencyConflictError,
    LinkReviewSnapshot,
    PostgresAuditStore,
    PostgresBuildStore,
    PostgresManifestStore,
)
from app.graph_loader import LOADER_VERSION
from app.graph_loader.checksum import graph_checksum
from app.graph_loader.loader import BuildIntegrityError, IncompatibleBuildError, Neo4jUnavailableError, verify_build
from app.graph_loader.projection import project
from app.impact_engine.classifier import TraversalData, classify_impact, traversal_data_from_projection
from app.impact_engine.models import DISCLAIMER, ValidatedChangeEvent, project_view
from app.impact_engine.service import ImpactPreconditionError, run_impact_assessment
from app.source_docs.manifest import freeze
from tests.support import DATA_ROOT, ORACLE, SOURCE_DOCS, baseline, frozen

IMPACT_ORACLE = ORACLE.parent / "eco-1042-impact.json"
MUTATIONS_FILE = DATA_ROOT / "fixtures" / "impact" / "mutations.yaml"


@pytest.fixture()
def db_engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'impact.db'}")
    try:
        init_schema(engine)
        yield engine
    finally:
        engine.dispose()


def _event_for_baseline() -> ValidatedChangeEvent:
    manifest, _ = frozen()
    eco_entry = manifest.entry("ECO")
    return ValidatedChangeEvent(
        eco_ref=eco_entry.doc_ref,
        eco_content_hash=eco_entry.sha256,
        manifest_id=manifest.manifest_id,
    )


def test_eco_1042_classification_matches_impact_oracle() -> None:
    oracle = json.loads(IMPACT_ORACLE.read_text(encoding="utf-8"))
    manifest, _ = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    traversal = traversal_data_from_projection(model, "ECO-1042")
    event = _event_for_baseline()

    run = classify_impact(
        run_id="RUN-oracle-test",
        event=event,
        manifest=manifest,
        build_id=f"{manifest.manifest_id}/0.1.0",
        graph_checksum=checksum,
        docs=docs,
        snapshot=LinkReviewSnapshot(high_water_mark=0, reviews_by_ref={}),
        traversal=traversal,
    )

    assert run.disclaimer == DISCLAIMER
    assert run.synthetic is True
    assert run.impact_rules_version == oracle["impact_rules_version"]
    assert [(f.classification, f.subject_key) for f in run.findings] == [
        (f["classification"], f["subject_key"]) for f in oracle["findings"]
    ]
    for actual, exp in zip(run.findings, oracle["findings"], strict=True):
        assert actual.link_key == exp["link_key"]
        assert actual.proposed_content == exp["proposed_content"]
        assert actual.label_revisions == exp["label_revisions"]
        assert actual.configurations == exp["configurations"]
        assert actual.markets == exp["markets"]
        assert actual.languages == exp["languages"]
        assert actual.packaging == exp["packaging"]
        assert sorted(r.row for r in actual.trace_rows) == exp["trace_rows"]
        assert sorted({r.requirement for r in actual.trace_rows}) == exp["requirements"]
        for row in actual.trace_rows:
            assert row.source_status == "SYNTHETIC_PLACEHOLDER"

    assert [e.link_key for e in run.excluded_links] == [e["link_key"] for e in oracle["excluded_links"]]
    assert run.declared_vs_computed.model_dump() == oracle["declared_vs_computed"]


def test_mutations_mut01_and_mut02_link_reviews(db_engine: Engine, tmp_path: Path) -> None:
    mutations = yaml.safe_load(MUTATIONS_FILE.read_text(encoding="utf-8"))["mutations"]
    mut01, mut02 = mutations[0], mutations[1]
    manifest, _ = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    traversal = traversal_data_from_projection(model, "ECO-1042")
    event = _event_for_baseline()
    audit = PostgresAuditStore(db_engine)

    # MUT-01: UNVERIFIED -> VERIFIED on INDIRECT link keeps REVIEW_REQUIRED (D10)
    rev1 = audit.record_link_review(**mut01["link_review"])
    snap1 = audit.snapshot_link_reviews(["LCS-CF3018@B#LE-014/DF-02"])
    run1 = classify_impact(
        run_id="RUN-mut01",
        event=event,
        manifest=manifest,
        build_id=f"{manifest.manifest_id}/0.1.0",
        graph_checksum=checksum,
        docs=docs,
        snapshot=snap1,
        traversal=traversal,
    )
    le014 = next(f for f in run1.findings if f.subject_key == "CF3018:LE-014")
    assert le014.classification == mut01["expected"]["le_014_classification"]
    assert le014.status_basis == mut01["expected"]["le_014_status_basis"]
    assert run1.status_high_water_mark == rev1.review_id

    # MUT-02 runs from clean baseline (UNVERIFIED -> REJECTED): REJECTED link is excluded and never traversed (G-11)
    mut02_engine = create_db_engine(f"sqlite:///{tmp_path / 'impact_mut02.db'}")
    try:
        init_schema(mut02_engine)
        audit2 = PostgresAuditStore(mut02_engine)
        audit2.record_link_review(**mut02["link_review"])
        snap2 = audit2.snapshot_link_reviews(["LCS-CF3018@B#LE-014/DF-02"])
        run2 = classify_impact(
            run_id="RUN-mut02",
            event=event,
            manifest=manifest,
            build_id=f"{manifest.manifest_id}/0.1.0",
            graph_checksum=checksum,
            docs=docs,
            snapshot=snap2,
            traversal=traversal,
        )
        assert not any(f.subject_key == "CF3018:LE-014" for f in run2.findings)
        excluded = {e.link_key: e for e in run2.excluded_links}
        assert excluded["CF3018:LE-014/DF-02"].status_basis == "REVIEW"
        assert excluded["CF3018:LE-014/DF-02"].effective_status == "REJECTED"
    finally:
        mut02_engine.dispose()


def test_runtime_gap_opens_when_trace_row_is_rejected_by_review(db_engine: Engine) -> None:
    manifest, _ = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    traversal = traversal_data_from_projection(model, "ECO-1042")
    event = _event_for_baseline()
    audit = PostgresAuditStore(db_engine)

    audit.record_link_review(
        evidence_ref="RTM-CF3018@A#ROW-011",
        doc_ref="RTM-CF3018@A",
        previous_status="VERIFIED",
        new_status="REJECTED",
        reviewer_id="USR-SYN-06",
        reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
        rationale="ROW-011 no longer valid",
    )
    snap = audit.snapshot_link_reviews(["RTM-CF3018@A#ROW-011"])
    run = classify_impact(
        run_id="RUN-gap-open",
        event=event,
        manifest=manifest,
        build_id=f"{manifest.manifest_id}/0.1.0",
        graph_checksum=checksum,
        docs=docs,
        snapshot=snap,
        traversal=traversal,
    )
    assert "GAP:V-11:RTM-CF3018@A#REQ-SYN-004/MKT-EU" in run.validation_summary.runtime_gaps
    assert "GAP:V-11:RTM-CF3018@A#REQ-SYN-004/MKT-EU" in run.validation_summary.in_scope_gaps


def test_mut03_missing_radiation_from_value_map_surfaces_ie06_gap(tmp_path: Path) -> None:
    import shutil

    from app.source_docs.reader import read_document_set

    for src in SOURCE_DOCS.glob("*.yaml"):
        shutil.copy2(src, tmp_path / src.name)
    lcs_path = tmp_path / "LCS-CF3018@B.yaml"
    lcs_path.write_text(
        lcs_path.read_text(encoding="utf-8").replace('          RADIATION: "Sterilized using irradiation."\n', ""),
        encoding="utf-8",
    )
    docs, findings = read_document_set(sorted(tmp_path.glob("*.yaml")))
    assert docs is not None and not findings
    manifest, _ = freeze(docs, tmp_path, "SYSTEM:pytest")
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    traversal = traversal_data_from_projection(model, "ECO-1042")
    event = ValidatedChangeEvent(
        eco_ref=manifest.entry("ECO").doc_ref,
        eco_content_hash=manifest.entry("ECO").sha256,
        manifest_id=manifest.manifest_id,
    )
    run = classify_impact(
        run_id="RUN-mut03",
        event=event,
        manifest=manifest,
        build_id=f"{manifest.manifest_id}/0.1.0",
        graph_checksum=checksum,
        docs=docs,
        snapshot=LinkReviewSnapshot(high_water_mark=0, reviews_by_ref={}),
        traversal=traversal,
    )
    le011 = next(f for f in run.findings if f.subject_key == "CF3018:LE-011")
    assert le011.classification == "REVIEW_REQUIRED"
    assert le011.proposed_content is None
    assert any(
        f.classification == "UNMAPPED_GAP" and f.subject_key == "GAP:IE-06:LCS-CF3018@B#LE-011/DF-01"
        for f in run.findings
    )


def test_ma15_unverified_trace_row_and_market_mismatch_warnings(db_engine: Engine) -> None:
    manifest, _ = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    base_traversal = traversal_data_from_projection(model, "ECO-1042")
    patched_applies = dict(base_traversal.req_applies_in)
    patched_applies["CF3018:REQ-SYN-001"] = ["REF:MKT-EU"]  # MKT-US config not in applies_in
    traversal: TraversalData = replace(
        base_traversal,
        req_applies_in=patched_applies,
    )
    audit = PostgresAuditStore(db_engine)
    audit.record_link_review(
        evidence_ref="RTM-CF3018@A#ROW-001",
        doc_ref="RTM-CF3018@A",
        previous_status="VERIFIED",
        new_status="UNVERIFIED",
        reviewer_id="USR-SYN-06",
        reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
        rationale="Re-checking ROW-001 mapping",
    )
    snap = audit.snapshot_link_reviews(["RTM-CF3018@A#ROW-001"])
    run = classify_impact(
        run_id="RUN-ma15",
        event=_event_for_baseline(),
        manifest=manifest,
        build_id=f"{manifest.manifest_id}/0.1.0",
        graph_checksum=checksum,
        docs=docs,
        snapshot=snap,
        traversal=traversal,
    )
    le010 = next(f for f in run.findings if f.subject_key == "CF3018:LE-010")
    assert le010.classification == "MUST_CHANGE"
    assert "UNVERIFIED_TRACE_ROW" in le010.trace_warnings
    assert "NON_APPLICABLE_CONFIG_MARKET" in le010.trace_warnings
    assert le010.non_applicable_config_markets == ["REF:MKT-US"]


def test_module_views_preserve_disclaimer_and_project_fields() -> None:
    manifest, _ = frozen()
    docs = baseline()
    model = project(docs, manifest)
    run = classify_impact(
        run_id="RUN-views",
        event=_event_for_baseline(),
        manifest=manifest,
        build_id=f"{manifest.manifest_id}/0.1.0",
        graph_checksum=graph_checksum(model.nodes, model.rels),
        docs=docs,
        snapshot=LinkReviewSnapshot(high_water_mark=0, reviews_by_ref={}),
        traversal=traversal_data_from_projection(model, "ECO-1042"),
    )
    payload = run.model_dump(mode="json")
    for mod in ("authoring", "compliance", "translation", "artwork", "workflow"):
        view = project_view(payload, mod)  # type: ignore[arg-type]
        assert view["disclaimer"] == DISCLAIMER
        assert view["module"] == mod
    wf_incomplete = project_view(payload, "workflow", decided_finding_ids={"FND-001"})
    assert wf_incomplete["ready_for_ccb_approval"] is False
    wf_complete = project_view(payload, "workflow", decided_finding_ids={f.finding_id for f in run.findings})
    assert wf_complete["ready_for_ccb_approval"] is True


class _FakeNeo4jDriver:
    """Minimal read-only fake Neo4j driver for service precondition & orchestration tests."""

    def __init__(
        self,
        build_id: str,
        checksum: str,
        model: Any,
        on_traverse: Callable[[], None] | None = None,
    ) -> None:
        self._build_id = build_id
        self._checksum = checksum
        self._model = model
        manifest_id, _, loader_version = build_id.partition("/")
        self._manifest_id = manifest_id
        self._loader_version = loader_version or "0.1.0"
        self._traversal = traversal_data_from_projection(model, "ECO-1042")
        self._on_traverse = on_traverse
        self._traversed_once = False
        self.build_queries = 0

    def execute_query(self, query: str, params: dict[str, Any] | None = None, **kwargs: Any) -> tuple:
        p = params or {}
        if "RETURN properties(b) AS props" in query:
            self.build_queries += 1
            return [
                {
                    "props": {
                        "build_id": self._build_id,
                        "manifest_id": self._manifest_id,
                        "loader_version": self._loader_version,
                        "ruleset_version": "SRC-RULES 1.0.0",
                        "state": "COMPLETE",
                        "checksum": self._checksum,
                        "node_count": len(self._model.nodes) + 1,
                        "rel_count": (
                            len(self._model.rels)
                            + len([n for n in self._model.nodes if n.label == "DocumentRevision"])
                        ),
                    }
                }
            ], None, None
        if "RETURN b.state AS state" in query:
            self.build_queries += 1
            return [_FakeRec({"state": "COMPLETE"})], None, None
        if "AS cross_build_count" in query:
            return [_FakeRec({"cross_build_count": 0})], None, None
        if "AS rogue_count" in query:
            return [_FakeRec({"rogue_count": 0})], None, None
        if "AS rogue_rel_count" in query:
            return [_FakeRec({"rogue_rel_count": 0})], None, None
        if "RETURN count(n) AS total_nodes" in query:
            return [_FakeRec({"total_nodes": len(self._model.nodes) + 1})], None, None
        if "RETURN count(r) AS total_rels" in query:
            doc_rev_count = len([n for n in self._model.nodes if n.label == "DocumentRevision"])
            return [_FakeRec({"total_rels": len(self._model.rels) + doc_rev_count})], None, None
        if "RETURN n.key AS key, properties(n) AS props" in query:
            for lbl in self._model.node_counts():
                if f"MATCH (n:{lbl} " in query:
                    return [
                        _FakeRec({"key": n.key, "props": {**dict(n.props), "build_id": self._build_id}})
                        for n in self._model.nodes
                        if n.label == lbl
                    ], None, None
            if "MATCH (n:GraphBuild " in query:
                return [_FakeRec({"key": self._build_id, "props": {"build_id": self._build_id}})], None, None
            return [], None, None
        if "RETURN r.link_uid AS uid, a.key AS from_key, b.key AS to_key, properties(r) AS props" in query:
            if "-[r:INCLUDES]->" in query:
                doc_refs = [n.key for n in self._model.nodes if n.label == "DocumentRevision"]
                return [
                    _FakeRec(
                        {
                            "uid": f"{self._manifest_id}|INCLUDES|{ref}",
                            "from_key": self._build_id,
                            "to_key": ref,
                            "props": {"build_id": self._build_id, "evidence_ref": self._manifest_id},
                        }
                    )
                    for ref in doc_refs
                ], None, None
            for rtype in self._model.rel_counts():
                if f"-[r:{rtype}]->" in query:
                    return [
                        _FakeRec(
                            {
                                "uid": r.link_uid,
                                "from_key": r.from_key,
                                "to_key": r.to_key,
                                "props": {**dict(r.props), "build_id": self._build_id},
                            }
                        )
                        for r in self._model.rels
                        if r.type == rtype
                    ], None, None
            return [], None, None
        if "MATCH (eco:ECO" in query:
            if self._on_traverse is not None and not self._traversed_once:
                self._traversed_once = True
                self._on_traverse()
            return [_FakeRec(r) for r in self._traversal.change_lines], None, None
        if "DERIVED_FROM" in query:
            return [_FakeRec(r) for r in self._traversal.links_by_param.get(p["parameter"], [])], None, None
        if "RETURN rev.key AS revision" in query:
            return [_FakeRec(r) for r in self._traversal.revisions_by_element.get(p["element"], [])], None, None
        if "WHERE cfg.key IN $keys" in query:
            rows = []
            for k in p.get("keys", []):
                ctx = self._traversal.gap_context_by_key.get(k)
                if ctx:
                    rows.append(
                        _FakeRec(
                            {
                                "configuration": k,
                                "revision": ctx["label_revisions"][0],
                                "market": ctx["markets"][0],
                                "language": ctx["languages"][0],
                                "packaging": ctx["packaging"][0],
                            }
                        )
                    )
            return rows, None, None
        if "RETURN cfg.key AS configuration" in query:
            return [_FakeRec(r) for r in self._traversal.configs_by_element.get(p["element"], [])], None, None
        if "WHERE req:Requirement" in query or "APPLIES_IN" in query:
            if "NOT EXISTS" in query:
                return [], None, None
            return [
                _FakeRec({"requirement": k, "markets": v})
                for k, v in self._traversal.req_applies_in.items()
            ], None, None
        if "TRACES_LANGUAGE" in query and "NOT EXISTS" in query:
            return [_FakeRec({"subject": "LCM-CF3018@A#CFG-008", "keys": ["CF3018:CFG-008"]})], None, None
        if "NOT EXISTS" in query:
            return [], None, None
        if "SATISFIED_BY" in query and "element" in p:
            return [_FakeRec(r) for r in self._traversal.trace_rows_by_element.get(p["element"], [])], None, None
        return [], None, None


class _FakeRec:
    def __init__(self, d: dict[str, Any]) -> None:
        self._d = d

    def __getitem__(self, k: str) -> Any:
        return self._d[k]

    def data(self) -> dict[str, Any]:
        return self._d


def test_service_preconditions_and_persistence(db_engine: Engine) -> None:
    manifest, report = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/0.1.0"

    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    builds = PostgresBuildStore(db_engine)
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    builds.complete_build(build_id, checksum, 58, 137)

    audit = PostgresAuditStore(db_engine)
    event = _event_for_baseline()
    drv = _FakeNeo4jDriver(build_id, checksum, model)

    # Requires UNDER_IMPACT_ASSESSMENT state
    with pytest.raises(ImpactPreconditionError, match="UNDER_IMPACT_ASSESSMENT"):
        run_impact_assessment(
            event=event,
            db_engine=db_engine,
            neo4j_driver=drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
        )

    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="PROPOSED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Raised ECO",
    )
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="UNDER_IMPACT_ASSESSMENT",
        actor_id="USR-SYN-03",
        actor_role="LABELING_LEAD",
        rationale="Assess ECO",
    )

    run = run_impact_assessment(
        event=event,
        db_engine=db_engine,
        neo4j_driver=drv,  # type: ignore[arg-type]
        data_root=DATA_ROOT,
        run_id="RUN-service-001",
    )
    persisted = audit.get_impact_run("RUN-service-001")
    assert persisted is not None
    assert persisted["run_id"] == run.run_id
    assert len(persisted["findings"]) == 4


def test_run_impact_assessment_rejects_eco_cancelled_during_neo4j_traversal(db_engine: Engine) -> None:
    manifest, report = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/0.1.0"

    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    builds = PostgresBuildStore(db_engine)
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    builds.complete_build(build_id, checksum, 58, 137)

    audit = PostgresAuditStore(db_engine)
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="PROPOSED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Raised ECO",
    )
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="UNDER_IMPACT_ASSESSMENT",
        actor_id="USR-SYN-03",
        actor_role="LABELING_LEAD",
        rationale="Assess ECO",
    )

    def _cancel_mid_traversal() -> None:
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="CANCELLED",
            actor_id="USR-SYN-07",
            actor_role="MANUFACTURING_ENGINEER",
            rationale="Cancelled while Neo4j traversal is in progress",
        )

    drv = _FakeNeo4jDriver(build_id, checksum, model, on_traverse=_cancel_mid_traversal)
    with pytest.raises(ImpactPreconditionError, match="CANCELLED"):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
            run_id="RUN-cancelled-mid-flight",
        )
    assert audit.current_eco_state("ECO-1042@A") == "CANCELLED"
    with Session(db_engine) as session:
        assert session.query(ImpactRunRow).count() == 0
        assert session.query(ImpactFindingRow).count() == 0


def test_run_impact_assessment_idempotency_replay_conflict_and_failure_release(db_engine: Engine) -> None:
    manifest, report = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/0.1.0"

    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    builds = PostgresBuildStore(db_engine)
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    builds.complete_build(build_id, checksum, 58, 137)

    audit = PostgresAuditStore(db_engine)
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="PROPOSED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Raised ECO",
    )
    drv = _FakeNeo4jDriver(build_id, checksum, model)

    # Precondition failure while ECO is PROPOSED must release the claim so retries work later
    with pytest.raises(ImpactPreconditionError, match="UNDER_IMPACT_ASSESSMENT"):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
            idempotency_key="svc-key-1",
        )

    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="UNDER_IMPACT_ASSESSMENT",
        actor_id="USR-SYN-03",
        actor_role="LABELING_LEAD",
        rationale="Start impact assessment",
    )

    first = run_impact_assessment(
        event=_event_for_baseline(),
        db_engine=db_engine,
        neo4j_driver=drv,  # type: ignore[arg-type]
        data_root=DATA_ROOT,
        idempotency_key="svc-key-1",
    )
    replay = run_impact_assessment(
        event=_event_for_baseline(),
        db_engine=db_engine,
        neo4j_driver=drv,  # type: ignore[arg-type]
        data_root=DATA_ROOT,
        idempotency_key="svc-key-1",
    )
    assert replay.run_id == first.run_id
    assert replay.model_dump(mode="json") == first.model_dump(mode="json")
    with Session(db_engine) as session:
        assert session.query(ImpactRunRow).count() == 1

    different_hash_event = ValidatedChangeEvent(
        eco_ref="ECO-1042@A",
        eco_content_hash="f" * 64,
        manifest_id=manifest.manifest_id,
    )
    with pytest.raises(IdempotencyConflictError):
        run_impact_assessment(
            event=different_hash_event,
            db_engine=db_engine,
            neo4j_driver=drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
            idempotency_key="svc-key-1",
        )


def test_run_impact_assessment_reconciles_loading_and_preserves_complete_on_outage(db_engine: Engine) -> None:
    from neo4j.exceptions import ServiceUnavailable

    manifest, report = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/0.1.0"

    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    builds = PostgresBuildStore(db_engine)
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")

    audit = PostgresAuditStore(db_engine)
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="PROPOSED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Raised ECO",
    )
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="UNDER_IMPACT_ASSESSMENT",
        actor_id="USR-SYN-03",
        actor_role="LABELING_LEAD",
        rationale="Start impact assessment",
    )

    # 1. Neo4j outage during LOADING does NOT mark PG LOADING as FAILED, and releases idempotency claim
    class _OutageDriver:
        def execute_query(self, *_args: object, **_kwargs: object) -> tuple:
            raise ServiceUnavailable("connection refused")

    with pytest.raises(Neo4jUnavailableError):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=_OutageDriver(),  # type: ignore[arg-type]
            data_root=DATA_ROOT,
            idempotency_key="outage-retry-1",
        )
    assert builds.get_build(build_id).state == "LOADING"  # type: ignore[union-attr]

    # 2. PG LOADING + corrupted Neo4j COMPLETE (missing node) refuses promotion and refuses run
    corrupt_model = type(
        "_CorruptModel",
        (),
        {
            "nodes": model.nodes[:-1],
            "rels": model.rels,
            "node_counts": lambda self=model: __import__("collections").Counter(n.label for n in model.nodes[:-1]),
            "rel_counts": model.rel_counts,
        },
    )()
    corrupt_drv = _FakeNeo4jDriver(build_id, checksum, corrupt_model)
    with pytest.raises(BuildIntegrityError):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=corrupt_drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
            idempotency_key="outage-retry-1",
        )
    assert builds.get_build(build_id).state != "COMPLETE"  # type: ignore[union-attr]

    # Reset cleanly and verify PG LOADING + valid verified Neo4j COMPLETE auto-repairs PG -> COMPLETE
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    valid_drv = _FakeNeo4jDriver(build_id, checksum, model)
    run = run_impact_assessment(
        event=_event_for_baseline(),
        db_engine=db_engine,
        neo4j_driver=valid_drv,  # type: ignore[arg-type]
        data_root=DATA_ROOT,
        idempotency_key="outage-retry-1",
    )
    assert run.build_id == build_id
    repaired = builds.get_build(build_id)
    assert repaired is not None and repaired.state == "COMPLETE" and repaired.checksum == checksum

    # 3. Historical PG COMPLETE + Neo4j missing/unavailable preserves PG COMPLETE intact!
    class _MissingDriver:
        def execute_query(self, query: str, *_args: object, **_kwargs: object) -> tuple:
            return [], None, None

    with pytest.raises(BuildIntegrityError):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=_MissingDriver(),  # type: ignore[arg-type]
            data_root=DATA_ROOT,
        )
    assert builds.get_build(build_id).state == "COMPLETE"  # type: ignore[union-attr]

    with pytest.raises(Neo4jUnavailableError):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=_OutageDriver(),  # type: ignore[arg-type]
            data_root=DATA_ROOT,
        )
    assert builds.get_build(build_id).state == "COMPLETE"  # type: ignore[union-attr]

    assert issubclass(BuildInProgressError, RuntimeError) and issubclass(BuildFailedError, RuntimeError)


def test_verify_build_strict_metadata_and_graph_integrity(db_engine: Engine) -> None:
    from collections import Counter

    manifest, _ = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/{LOADER_VERSION}"
    exp_nodes = model.node_counts() + Counter({"GraphBuild": 1})
    exp_rels = model.rel_counts() + Counter({"INCLUDES": len(manifest.entries)})
    tot_nodes = sum(exp_nodes.values())
    tot_rels = sum(exp_rels.values())

    class _MutatingDriver(_FakeNeo4jDriver):
        def __init__(self) -> None:
            super().__init__(build_id, checksum, model)
            self.props_override: dict[str, Any] = {}
            self.cross_build = 0
            self.rogue_nodes = 0
            self.rogue_rels = 0
            self.drop_includes = False
            self.extra_includes = False

        def execute_query(self, query: str, params: dict[str, Any] | None = None, **kwargs: Any) -> tuple:
            if "AS cross_build_count" in query:
                return [_FakeRec({"cross_build_count": self.cross_build})], None, None
            if "AS rogue_count" in query:
                return [_FakeRec({"rogue_count": self.rogue_nodes})], None, None
            if "AS rogue_rel_count" in query:
                return [_FakeRec({"rogue_rel_count": self.rogue_rels})], None, None
            res, s, k = super().execute_query(query, params, **kwargs)
            if "RETURN properties(b) AS props" in query and res:
                res = [{"props": {**res[0]["props"], **self.props_override}}]
            if "RETURN count(r) AS total_rels" in query and res:
                delta = -1 if self.drop_includes else (1 if self.extra_includes else 0)
                if delta:
                    res = [_FakeRec({"total_rels": res[0]["total_rels"] + delta})]
            if "-[r:INCLUDES]->" in query:
                if self.drop_includes:
                    res = res[:-1]
                elif self.extra_includes:
                    res = [
                        *res,
                        _FakeRec(
                            {
                                "uid": "extra",
                                "from_key": build_id,
                                "to_key": "ROGUE@A",
                                "props": {"build_id": build_id},
                            }
                        ),
                    ]
            return res, s, k

    drv = _MutatingDriver()
    # Valid baseline succeeds
    props = verify_build(
        drv,  # type: ignore[arg-type]
        "neo4j",
        build_id,
        checksum,
        exp_nodes,
        exp_rels,
        expected_manifest_id=manifest.manifest_id,
        expected_loader_version=LOADER_VERSION,
        expected_ruleset_version=manifest.ruleset_version,
        expected_doc_refs=manifest.doc_refs,
    )
    assert props["loader_version"] == LOADER_VERSION

    # Loader compatibility failures -> IncompatibleBuildError (distinct from BuildIntegrityError)
    assert not issubclass(IncompatibleBuildError, BuildIntegrityError)
    for bad_lv in ("0.0.9", "unknown", "", None):
        drv.props_override = {"loader_version": bad_lv}
        with pytest.raises(IncompatibleBuildError):
            verify_build(
                drv,  # type: ignore[arg-type]
                "neo4j",
                build_id,
                checksum,
                exp_nodes,
                exp_rels,
                expected_manifest_id=manifest.manifest_id,
                expected_loader_version=LOADER_VERSION,
                expected_ruleset_version=manifest.ruleset_version,
                expected_doc_refs=manifest.doc_refs,
            )

    # Metadata corruption -> BuildIntegrityError
    for bad_props in (
        {"build_id": "MAN-wrong/0.1.0"},
        {"manifest_id": "MAN-0000000000000000"},
        {"ruleset_version": None},
        {"ruleset_version": "SRC-RULES 0.0.1"},
        {"state": "LOADING"},
        {"checksum": "sha256:" + ("0" * 64)},
        {"node_count": tot_nodes - 1},
        {"rel_count": tot_rels + 1},
    ):
        drv.props_override = bad_props
        with pytest.raises(BuildIntegrityError):
            verify_build(
                drv,  # type: ignore[arg-type]
                "neo4j",
                build_id,
                checksum,
                exp_nodes,
                exp_rels,
                expected_manifest_id=manifest.manifest_id,
                expected_loader_version=LOADER_VERSION,
                expected_ruleset_version=manifest.ruleset_version,
                expected_doc_refs=manifest.doc_refs,
            )

    # Graph structural ownership & INCLUDES checks -> BuildIntegrityError
    drv.props_override = {}
    drv.cross_build = 1
    with pytest.raises(BuildIntegrityError, match="cross-build"):
        verify_build(drv, "neo4j", build_id, checksum, exp_nodes, exp_rels, expected_doc_refs=manifest.doc_refs)  # type: ignore[arg-type]
    drv.cross_build = 0

    drv.rogue_nodes = 1
    with pytest.raises(BuildIntegrityError, match="rogue"):
        verify_build(drv, "neo4j", build_id, checksum, exp_nodes, exp_rels, expected_doc_refs=manifest.doc_refs)  # type: ignore[arg-type]
    drv.rogue_nodes = 0

    drv.rogue_rels = 1
    with pytest.raises(BuildIntegrityError, match="rogue"):
        verify_build(drv, "neo4j", build_id, checksum, exp_nodes, exp_rels, expected_doc_refs=manifest.doc_refs)  # type: ignore[arg-type]
    drv.rogue_rels = 0

    drv.drop_includes = True
    with pytest.raises(BuildIntegrityError, match="INCLUDES"):
        verify_build(drv, "neo4j", build_id, checksum, exp_nodes, exp_rels, expected_doc_refs=manifest.doc_refs)  # type: ignore[arg-type]
    drv.drop_includes = False

    drv.extra_includes = True
    with pytest.raises(BuildIntegrityError, match="INCLUDES"):
        verify_build(drv, "neo4j", build_id, checksum, exp_nodes, exp_rels, expected_doc_refs=manifest.doc_refs)  # type: ignore[arg-type]
    drv.extra_includes = False


def test_run_impact_assessment_rejects_incompatible_and_corrupted_complete_build(db_engine: Engine) -> None:
    manifest, report = frozen()
    docs = baseline()
    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)

    audit = PostgresAuditStore(db_engine)
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="PROPOSED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Raised ECO",
    )
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="UNDER_IMPACT_ASSESSMENT",
        actor_id="USR-SYN-03",
        actor_role="LABELING_LEAD",
        rationale="Assess ECO",
    )

    # Incompatible historical loader build is never selected silently -> IncompatibleBuildError
    old_build = f"{manifest.manifest_id}/0.0.9"
    builds = PostgresBuildStore(db_engine)
    builds.start_build(old_build, manifest.manifest_id, "0.0.9")
    builds.complete_build(old_build, checksum, 58, 137)
    old_drv = _FakeNeo4jDriver(old_build, checksum, model)
    with pytest.raises(IncompatibleBuildError):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=old_drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
        )

    # Compatible PG COMPLETE build with corrupted Neo4j (rogue label) -> BuildIntegrityError, PG COMPLETE stays COMPLETE
    cur_build = f"{manifest.manifest_id}/{LOADER_VERSION}"
    builds.start_build(cur_build, manifest.manifest_id, LOADER_VERSION)
    builds.complete_build(cur_build, checksum, 58, 137)

    class _RogueDriver(_FakeNeo4jDriver):
        def execute_query(self, query: str, params: dict[str, Any] | None = None, **kwargs: Any) -> tuple:
            if "AS rogue_count" in query:
                return [_FakeRec({"rogue_count": 1})], None, None
            return super().execute_query(query, params, **kwargs)

    with pytest.raises(BuildIntegrityError):
        run_impact_assessment(
            event=_event_for_baseline(),
            db_engine=db_engine,
            neo4j_driver=_RogueDriver(cur_build, checksum, model),  # type: ignore[arg-type]
            data_root=DATA_ROOT,
        )
    assert builds.get_build(cur_build).state == "COMPLETE"  # type: ignore[union-attr]
