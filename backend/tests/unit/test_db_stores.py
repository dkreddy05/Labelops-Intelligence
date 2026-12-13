"""Unit tests for PostgreSQL/SQLite persistence stores, append-only triggers, and reconciler."""

from __future__ import annotations

from pathlib import Path
from threading import Barrier, Thread

import pytest
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.db.engine import create_db_engine, init_schema
from app.db.models import EcoLifecycleRow, GraphBuildRow, ImpactFindingRow, ImpactRunIdempotencyRow, ImpactRunRow
from app.db.stores import (
    _LINK_REVIEWS_HWM_LOCK_KEY,
    BuildConflictError,
    BuildFailedError,
    BuildInProgressError,
    BuildReconciliationError,
    IdempotencyConflictError,
    IdempotencyInProgressError,
    PostgresAuditStore,
    PostgresBuildStore,
    PostgresManifestStore,
    VerifiedBuildEvidence,
    WorkflowTransitionError,
    build_advisory_lock_key,
    eco_advisory_lock_key,
)
from app.graph_loader import LOADER_VERSION
from tests.support import MANIFESTS, frozen


@pytest.fixture()
def db_engine(tmp_path: Path) -> Engine:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_schema(engine)
    return engine


def test_manifest_import_and_roundtrip(db_engine: Engine) -> None:
    store = PostgresManifestStore(db_engine)
    manifest_file = next(MANIFESTS.glob("MAN-*.json"))
    _, report = frozen()
    imported = store.import_manifest_file(manifest_file, report=report)
    loaded = store.get_manifest(imported.manifest_id)
    assert loaded == imported
    findings = store.get_validation_findings(imported.manifest_id)
    assert any(f["gap_id"] == "GAP:V-13:LCM-CF3018@A#CFG-008" for f in findings)


def test_append_only_triggers_block_update_and_delete(db_engine: Engine) -> None:
    manifest_store = PostgresManifestStore(db_engine)
    manifest, _ = frozen()
    manifest_store.save_manifest(manifest)

    audit = PostgresAuditStore(db_engine)
    review = audit.record_link_review(
        evidence_ref="LCS-CF3018@B#LE-014/DF-02",
        doc_ref="LCS-CF3018@B",
        previous_status="UNVERIFIED",
        new_status="VERIFIED",
        reviewer_id="USR-SYN-06",
        reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
        rationale="Reviewed sterilization coupling",
    )

    with pytest.raises(IntegrityError):
        with db_engine.begin() as conn:
            conn.execute(
                text("UPDATE link_reviews SET new_status = 'REJECTED' WHERE review_id = :rid"),
                {"rid": review.review_id},
            )

    with pytest.raises(IntegrityError):
        with db_engine.begin() as conn:
            conn.execute(
                text("DELETE FROM link_reviews WHERE review_id = :rid"),
                {"rid": review.review_id},
            )


def test_build_reconciler_repairs_loading_state(db_engine: Engine) -> None:
    manifest_store = PostgresManifestStore(db_engine)
    manifest, _ = frozen()
    manifest_store.save_manifest(manifest)

    builds = PostgresBuildStore(db_engine)
    build_id = f"{manifest.manifest_id}/0.1.0"
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    valid_checksum = "sha256:" + ("a" * 64)
    outcome = builds.reconcile_build(
        build_id,
        {
            "build_id": build_id,
            "manifest_id": manifest.manifest_id,
            "loader_version": "0.1.0",
            "state": "COMPLETE",
            "checksum": valid_checksum,
            "node_count": 58,
            "rel_count": 137,
        },
        verified_evidence=VerifiedBuildEvidence(
            build_id=build_id,
            manifest_id=manifest.manifest_id,
            loader_version="0.1.0",
            checksum=valid_checksum,
            node_count=58,
            rel_count=137,
        ),
    )
    assert outcome == "REPAIRED_PG_COMPLETE"
    row = builds.get_build(build_id)
    assert row is not None and row.state == "COMPLETE" and row.checksum == valid_checksum
    # Repeated reconciliation is idempotent
    again = builds.reconcile_build(
        build_id,
        {
            "build_id": build_id,
            "manifest_id": manifest.manifest_id,
            "loader_version": "0.1.0",
            "state": "COMPLETE",
            "checksum": valid_checksum,
            "node_count": 58,
            "rel_count": 137,
        },
    )
    assert again == "CONSISTENT"


def test_eco_workflow_enforces_w01_and_w02_gates(db_engine: Engine) -> None:
    audit = PostgresAuditStore(db_engine)
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="PROPOSED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Raised ECO",
    )
    with pytest.raises(WorkflowTransitionError):
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="APPROVED",
            actor_id="USR-SYN-08",
            actor_role="CCB_CHAIR",
            rationale="Cannot skip assessment",
        )
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="UNDER_IMPACT_ASSESSMENT",
        actor_id="USR-SYN-03",
        actor_role="LABELING_LEAD",
        rationale="Started assessment",
    )
    assert audit.current_eco_state("ECO-1042@A") == "UNDER_IMPACT_ASSESSMENT"


def test_sqlite_enforces_foreign_keys(db_engine: Engine) -> None:
    with pytest.raises(IntegrityError):
        with Session(db_engine) as session:
            session.add(
                GraphBuildRow(
                    build_id="MAN-0000000000000000/0.1.0",
                    manifest_id="MAN-0000000000000000",
                    loader_version="0.1.0",
                    state="LOADING",
                )
            )
            session.commit()


def test_alembic_upgrade_single_transaction_and_offline_sql(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    backend_dir = Path(__file__).resolve().parents[2]

    # 1. Offline --sql generation for PostgreSQL must emit extension, tables, and triggers
    offline_cfg = Config(str(backend_dir / "alembic.ini"))
    offline_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    offline_cfg.set_main_option("sqlalchemy.url", "postgresql+psycopg://user:pass@localhost:5432/labelops")
    command.upgrade(offline_cfg, "head", sql=True)
    emitted = capsys.readouterr().out
    assert "CREATE EXTENSION IF NOT EXISTS vector" in emitted
    assert "CREATE TABLE manifests" in emitted
    assert "CREATE TRIGGER trg_link_reviews_no_update" in emitted
    assert "CREATE TABLE impact_run_idempotency" in emitted
    assert "CREATE INDEX ix_impact_run_idempotency_expires_at" in emitted
    assert ";;" not in emitted

    # 2. Online upgrade: 0 -> 0001 creates ONLY the 12 historical tables (not impact_run_idempotency)
    orig_begin = Engine.begin
    begin_calls = 0

    def _counting_begin(self: Engine, *args: object, **kwargs: object) -> object:
        nonlocal begin_calls
        begin_calls += 1
        return orig_begin(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Engine, "begin", _counting_begin)
    db_path = tmp_path / "alembic_test.db"
    online_cfg = Config(str(backend_dir / "alembic.ini"))
    online_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    online_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(online_cfg, "0001_initial_schema")
    assert begin_calls == 0

    engine = create_db_engine(f"sqlite:///{db_path}")
    try:
        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert ver == "0001_initial_schema"
            tables_0001 = {
                r[0]
                for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'")).fetchall()
            }
            assert "manifests" in tables_0001
            assert "impact_runs" in tables_0001
            assert "impact_run_idempotency" not in tables_0001

        # 3. Existing 0001 -> 0002 creates impact_run_idempotency + matches Base.metadata cleanly
        command.upgrade(online_cfg, "head")
        command.check(online_cfg)
        assert begin_calls == 0

        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert ver == "0002_impact_run_idempotency"
            triggers = {
                r[0]
                for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'")).fetchall()
            }
            assert "trg_link_reviews_no_update" in triggers
            assert "trg_impact_runs_no_update" in triggers
            tables_0002 = {
                r[0]
                for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'")).fetchall()
            }
            assert "impact_run_idempotency" in tables_0002

        # 4. Downgrade 0002 -> 0001 and re-upgrade head cleanly
        command.downgrade(online_cfg, "0001_initial_schema")
        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert ver == "0001_initial_schema"
            tables = {
                r[0]
                for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'")).fetchall()
            }
            assert "impact_run_idempotency" not in tables

        command.upgrade(online_cfg, "head")
        command.check(online_cfg)
        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert ver == "0002_impact_run_idempotency"
            tables = {
                r[0]
                for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'")).fetchall()
            }
            assert "impact_run_idempotency" in tables
    finally:
        engine.dispose()

    # 5. Fresh DB zero -> head directly passes alembic check
    fresh_path = tmp_path / "alembic_fresh.db"
    fresh_cfg = Config(str(backend_dir / "alembic.ini"))
    fresh_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    fresh_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{fresh_path}")
    command.upgrade(fresh_cfg, "head")
    command.check(fresh_cfg)


def test_advisory_lock_key_namespaces_are_disjoint_and_deterministic() -> None:
    assert _LINK_REVIEWS_HWM_LOCK_KEY > 0
    samples = ["ECO-1042@A", "ECO-1042@B", "1", "hwm:link_reviews", "labelops:hwm:link_reviews"]
    keys = [eco_advisory_lock_key(s) for s in samples]
    assert len(set(keys)) == len(samples)
    for sample, key in zip(samples, keys, strict=True):
        assert key < 0
        assert key != _LINK_REVIEWS_HWM_LOCK_KEY
        assert key == eco_advisory_lock_key(sample)
        assert -(2**63) <= key <= (2**63) - 1


def test_decisions_and_required_impact_run_enforce_under_impact_assessment(db_engine: Engine) -> None:
    manifest, report = frozen()
    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    build_id = f"{manifest.manifest_id}/0.1.0"
    builds = PostgresBuildStore(db_engine)
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    builds.complete_build(build_id, "sha256:test", 58, 137)

    audit = PostgresAuditStore(db_engine)
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="PROPOSED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Raised ECO",
    )

    payload = {
        "run_id": "RUN-guard-001",
        "manifest_id": manifest.manifest_id,
        "eco_ref": "ECO-1042@A",
        "eco_content_hash": manifest.entry("ECO").sha256,
        "build_id": build_id,
        "graph_checksum": "sha256:test",
        "src_rules_version": manifest.ruleset_version,
        "impact_rules_version": "IMPACT-RULES 1.0.0",
        "status_high_water_mark": 0,
        "findings": [
            {
                "finding_id": "FND-001",
                "classification": "MUST_CHANGE",
                "subject_key": "CF3018:LE-010",
                "link_key": "CF3018:LE-010/DF-01",
                "evidence_ref": "LCS-CF3018@B#LE-010/DF-01",
            }
        ],
        "disclaimer": "SYNTHETIC",
    }

    # Cannot persist required run while still PROPOSED
    with pytest.raises(WorkflowTransitionError, match="UNDER_IMPACT_ASSESSMENT"):
        audit.save_impact_run(payload, require_eco_state="UNDER_IMPACT_ASSESSMENT")
    assert audit.get_impact_run("RUN-guard-001") is None

    # Move to UNDER_IMPACT_ASSESSMENT and persist run
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="UNDER_IMPACT_ASSESSMENT",
        actor_id="USR-SYN-03",
        actor_role="LABELING_LEAD",
        rationale="Start assessment",
    )
    audit.save_impact_run(payload, require_eco_state="UNDER_IMPACT_ASSESSMENT")

    # Cancel ECO, then confirm CCB & finding decisions and new runs are all rejected
    audit.record_eco_transition(
        eco_ref="ECO-1042@A",
        to_state="CANCELLED",
        actor_id="USR-SYN-07",
        actor_role="MANUFACTURING_ENGINEER",
        rationale="Withdrawn",
    )
    with pytest.raises(WorkflowTransitionError, match="UNDER_IMPACT_ASSESSMENT"):
        audit.record_ccb_decision(
            eco_ref="ECO-1042@A",
            run_id="RUN-guard-001",
            decision="APPROVED",
            decided_by_id="USR-SYN-08",
            decided_by_role="CCB_CHAIR",
            rationale="Too late",
        )
    with pytest.raises(WorkflowTransitionError, match="UNDER_IMPACT_ASSESSMENT"):
        audit.record_finding_decision(
            run_id="RUN-guard-001",
            finding_id="FND-001",
            decision="ACCEPTED",
            decided_by_id="USR-SYN-03",
            decided_by_role="LABELING_LEAD",
            rationale="Too late",
        )
    payload_after = {**payload, "run_id": "RUN-guard-002"}
    with pytest.raises(WorkflowTransitionError, match="UNDER_IMPACT_ASSESSMENT"):
        audit.save_impact_run(payload_after, require_eco_state="UNDER_IMPACT_ASSESSMENT")
    with Session(db_engine) as session:
        assert session.get(ImpactRunRow, "RUN-guard-002") is None


def test_concurrent_sqlite_eco_transitions_exactly_one_wins(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'concurrent.db'}"
    engine = create_db_engine(db_url)
    init_schema(engine)
    audit = PostgresAuditStore(engine)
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

    barrier = Barrier(2)
    results: list[str] = []
    unexpected: list[BaseException] = []

    def _transition(target: str) -> None:
        local_engine = create_db_engine(db_url)
        try:
            local_store = PostgresAuditStore(local_engine)
            barrier.wait(timeout=5)
            try:
                local_store.record_eco_transition(
                    eco_ref="ECO-1042@A",
                    to_state=target,
                    actor_id="USR-SYN-08",
                    actor_role="CCB_CHAIR",
                    rationale=f"Race to {target}",
                )
                results.append(f"OK:{target}")
            except WorkflowTransitionError:
                results.append(f"CONFLICT:{target}")
        except BaseException as exc:  # noqa: BLE001
            unexpected.append(exc)
        finally:
            local_engine.dispose()

    t1 = Thread(target=_transition, args=("REJECTED",))
    t2 = Thread(target=_transition, args=("CANCELLED",))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert not t1.is_alive() and not t2.is_alive()
    assert not unexpected
    assert len([r for r in results if r.startswith("OK:")]) == 1
    assert len([r for r in results if r.startswith("CONFLICT:")]) == 1
    with Session(engine) as session:
        rows = list(session.query(EcoLifecycleRow).filter_by(eco_ref="ECO-1042@A").all())
        assert len(rows) == 3
    engine.dispose()


def test_store_record_eco_transition_enforces_w05_directly(tmp_path: Path) -> None:
    import yaml

    from tests.support import copy_data_root, ps_c_payload

    data_root = copy_data_root(tmp_path)
    db_url = f"sqlite:///{tmp_path / 'store_w05.db'}"
    engine = create_db_engine(db_url)
    try:
        init_schema(engine)
        manifest, report = frozen()
        PostgresManifestStore(engine).save_manifest(manifest, report=report)
        build_id = f"{manifest.manifest_id}/0.1.0"
        builds = PostgresBuildStore(engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, "sha256:test", 58, 137)

        audit = PostgresAuditStore(engine)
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
            rationale="Start assessment",
        )
        run_id = "RUN-store-w05"
        audit.save_impact_run(
            {
                "run_id": run_id,
                "manifest_id": manifest.manifest_id,
                "eco_ref": "ECO-1042@A",
                "eco_content_hash": manifest.entry("ECO").sha256,
                "build_id": build_id,
                "graph_checksum": "sha256:test",
                "src_rules_version": manifest.ruleset_version,
                "impact_rules_version": "IMPACT-RULES 1.0.0",
                "status_high_water_mark": 0,
                "findings": [
                    {
                        "finding_id": "FND-001",
                        "classification": "MUST_CHANGE",
                        "subject_key": "CF3018:LE-010",
                        "link_key": "CF3018:LE-010/DF-01",
                        "evidence_ref": "LCS-CF3018@B#LE-010/DF-01",
                    }
                ],
                "disclaimer": "SYNTHETIC",
            },
            require_eco_state="UNDER_IMPACT_ASSESSMENT",
        )
        audit.record_finding_decision(
            run_id=run_id,
            finding_id="FND-001",
            decision="ACCEPTED",
            decided_by_id="USR-SYN-03",
            decided_by_role="LABELING_LEAD",
            rationale="Accepted",
        )
        ccb = audit.record_ccb_decision(
            eco_ref="ECO-1042@A",
            run_id=run_id,
            decision="APPROVED",
            decided_by_id="USR-SYN-08",
            decided_by_role="CCB_CHAIR",
            rationale="Approved",
        )
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="APPROVED",
            actor_id="USR-SYN-08",
            actor_role="CCB_CHAIR",
            rationale="CCB Approved",
            ccb_decision_id=ccb.decision_id,
            run_id=run_id,
        )

        # Direct call without data_root or without PS-CF3018@C.yaml must be refused by W-05
        with pytest.raises(WorkflowTransitionError, match="W-05"):
            audit.record_eco_transition(
                eco_ref="ECO-1042@A",
                to_state="IMPLEMENTED",
                actor_id="USR-SYN-07",
                actor_role="MANUFACTURING_ENGINEER",
                rationale="No data_root",
            )
        with pytest.raises(WorkflowTransitionError, match="W-05"):
            audit.record_eco_transition(
                eco_ref="ECO-1042@A",
                to_state="IMPLEMENTED",
                actor_id="USR-SYN-07",
                actor_role="MANUFACTURING_ENGINEER",
                rationale="PS-CF3018@C not released yet",
                data_root=data_root,
                implemented_ps_ref="PS-CF3018@C",
            )

        (data_root / "source-docs" / "PS-CF3018@C.yaml").write_text(
            yaml.safe_dump(ps_c_payload(), sort_keys=False),
            encoding="utf-8",
        )
        row = audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="IMPLEMENTED",
            actor_id="USR-SYN-07",
            actor_role="MANUFACTURING_ENGINEER",
            rationale="PS-CF3018@C released",
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )
        assert row.to_state == "IMPLEMENTED"
    finally:
        engine.dispose()


def test_record_link_review_isolates_latest_status_per_canonical_link(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'link_isolation.db'}")
    try:
        init_schema(engine)
        audit = PostgresAuditStore(engine)

        # Link A starts UNVERIFIED -> transition to REJECTED
        r_a1 = audit.record_link_review(
            evidence_ref="LCS-CF3018@B#LE-014/DF-02",
            doc_ref="LCS-CF3018@B",
            previous_status="UNVERIFIED",
            new_status="REJECTED",
            reviewer_id="USR-SYN-06",
            reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
            rationale="Link A rejected",
            expected_initial_status="UNVERIFIED",
        )
        assert r_a1.new_status == "REJECTED"

        # Link B has no review yet (expected_initial_status="VERIFIED"); Link A's status must not leak to Link B
        with pytest.raises(WorkflowTransitionError, match="VERIFIED"):
            audit.record_link_review(
                evidence_ref="RTM-CF3018@A#ROW-011",
                doc_ref="RTM-CF3018@A",
                previous_status="REJECTED",
                new_status="UNVERIFIED",
                reviewer_id="USR-SYN-06",
                reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
                rationale="Wrong status from Link A",
                expected_initial_status="VERIFIED",
            )

        r_b1 = audit.record_link_review(
            evidence_ref="RTM-CF3018@A#ROW-011",
            doc_ref="RTM-CF3018@A",
            previous_status="VERIFIED",
            new_status="UNVERIFIED",
            reviewer_id="USR-SYN-06",
            reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
            rationale="Link B uses expected_initial_status",
            expected_initial_status="VERIFIED",
        )
        assert r_b1.new_status == "UNVERIFIED"

        # Once Link B has a review, expected_initial_status is ignored and its latest status ("UNVERIFIED") rules
        with pytest.raises(WorkflowTransitionError, match="UNVERIFIED"):
            audit.record_link_review(
                evidence_ref="RTM-CF3018@A#ROW-011",
                doc_ref="RTM-CF3018@A",
                previous_status="VERIFIED",
                new_status="REJECTED",
                reviewer_id="USR-SYN-06",
                reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
                rationale="Stale initial status",
                expected_initial_status="VERIFIED",
            )
        r_b2 = audit.record_link_review(
            evidence_ref="RTM-CF3018@A#ROW-011",
            doc_ref="RTM-CF3018@A",
            previous_status="UNVERIFIED",
            new_status="REJECTED",
            reviewer_id="USR-SYN-06",
            reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
            rationale="Link B second review",
            expected_initial_status="VERIFIED",
        )
        assert r_b2.new_status == "REJECTED"

        # Link A retains its own independent latest status ("REJECTED")
        r_a2 = audit.record_link_review(
            evidence_ref="LCS-CF3018@B#LE-014/DF-02",
            doc_ref="LCS-CF3018@B",
            previous_status="REJECTED",
            new_status="VERIFIED",
            reviewer_id="USR-SYN-06",
            reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
            rationale="Link A second review",
            expected_initial_status="UNVERIFIED",
        )
        assert r_a2.new_status == "VERIFIED"

        snap = audit.snapshot_link_reviews(["LCS-CF3018@B#LE-014/DF-02", "RTM-CF3018@A#ROW-011"])
        assert snap.reviews_by_ref["LCS-CF3018@B#LE-014/DF-02"].new_status == "VERIFIED"
        assert snap.reviews_by_ref["RTM-CF3018@A#ROW-011"].new_status == "REJECTED"
    finally:
        engine.dispose()


def test_idempotency_claim_fencing_lease_expiry_and_failure_release(tmp_path: Path) -> None:
    from datetime import UTC, datetime, timedelta

    engine = create_db_engine(f"sqlite:///{tmp_path / 'idem_store.db'}")
    try:
        init_schema(engine)
        manifest, report = frozen()
        PostgresManifestStore(engine).save_manifest(manifest, report=report)
        builds = PostgresBuildStore(engine)
        build_id = f"{manifest.manifest_id}/0.1.0"
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, "sha256:test", 58, 137)

        audit = PostgresAuditStore(engine)
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="PROPOSED",
            actor_id="USR-SYN-07",
            actor_role="MANUFACTURING_ENGINEER",
            rationale="Setup",
        )
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="UNDER_IMPACT_ASSESSMENT",
            actor_id="USR-SYN-03",
            actor_role="LABELING_LEAD",
            rationale="Setup",
        )

        # 1. Acquire active lease; concurrent duplicate and payload mismatch both fail closed
        claim1, replay = audit.acquire_impact_run_idempotency(
            scope="POST:/impact-runs",
            idempotency_key="key-fence-1",
            request_hash="a" * 64,
            lease_seconds=120,
            retention_seconds=86400,
        )
        assert claim1 is not None and replay is None

        with pytest.raises(IdempotencyInProgressError):
            audit.acquire_impact_run_idempotency(
                scope="POST:/impact-runs",
                idempotency_key="key-fence-1",
                request_hash="a" * 64,
            )
        with pytest.raises(IdempotencyConflictError):
            audit.acquire_impact_run_idempotency(
                scope="POST:/impact-runs",
                idempotency_key="key-fence-1",
                request_hash="b" * 64,
            )

        # 2. Failed request releases only its own IN_PROGRESS claim
        audit.release_impact_run_idempotency(claim1)
        claim2, _ = audit.acquire_impact_run_idempotency(
            scope="POST:/impact-runs",
            idempotency_key="key-fence-1",
            request_hash="b" * 64,
            lease_seconds=120,
        )
        assert claim2 is not None and claim2.claim_token != claim1.claim_token

        # Old claim_token cannot release claim2
        audit.release_impact_run_idempotency(claim1)
        with Session(engine) as session:
            row = session.get(ImpactRunIdempotencyRow, ("POST:/impact-runs", "key-fence-1"))
            assert row is not None and row.claim_token == claim2.claim_token

        # 3. Stale lease expires -> worker 3 takes over -> stale worker 2 is fenced on save_impact_run
        past = datetime.now(UTC) - timedelta(seconds=10)
        with Session(engine) as session:
            row = session.get(ImpactRunIdempotencyRow, ("POST:/impact-runs", "key-fence-1"))
            assert row is not None
            row.lease_expires_at = past
            session.commit()

        claim3, _ = audit.acquire_impact_run_idempotency(
            scope="POST:/impact-runs",
            idempotency_key="key-fence-1",
            request_hash="b" * 64,
            lease_seconds=120,
        )
        assert claim3 is not None and claim3.claim_token != claim2.claim_token

        base_payload = {
            "run_id": "RUN-stale-worker",
            "manifest_id": manifest.manifest_id,
            "eco_ref": "ECO-1042@A",
            "eco_content_hash": manifest.entry("ECO").sha256,
            "build_id": build_id,
            "graph_checksum": "sha256:test",
            "src_rules_version": "SRC-RULES 1.0.0",
            "impact_rules_version": "IMPACT-RULES 1.0.0",
            "status_high_water_mark": 0,
            "findings": [
                {
                    "finding_id": "FND-1",
                    "classification": "MUST_CHANGE",
                    "subject_key": "CF3018:LE-010",
                    "evidence_ref": "LCS-CF3018@B#LE-010/DF-01",
                }
            ],
            "synthetic": True,
            "disclaimer": "Synthetic",
        }
        with pytest.raises(IdempotencyConflictError):
            audit.save_impact_run(
                base_payload,
                require_eco_state="UNDER_IMPACT_ASSESSMENT",
                idempotency_claim=claim2,
            )
        with Session(engine) as session:
            assert session.query(ImpactRunRow).count() == 0
            assert session.query(ImpactFindingRow).count() == 0

        # Winner worker 3 commits ImpactRun + ImpactFindings + COMPLETED atomically
        winner_payload = {**base_payload, "run_id": "RUN-winner-3"}
        saved = audit.save_impact_run(
            winner_payload,
            require_eco_state="UNDER_IMPACT_ASSESSMENT",
            idempotency_claim=claim3,
        )
        assert saved.run_id == "RUN-winner-3"

        # Replay returns persisted payload without new DB row
        none_claim, replay_payload = audit.acquire_impact_run_idempotency(
            scope="POST:/impact-runs",
            idempotency_key="key-fence-1",
            request_hash="b" * 64,
        )
        assert none_claim is None and replay_payload is not None
        assert replay_payload["run_id"] == "RUN-winner-3"

        # Purge removes expired idempotency entries only, leaving impact_runs immutable
        with Session(engine) as session:
            row = session.get(ImpactRunIdempotencyRow, ("POST:/impact-runs", "key-fence-1"))
            assert row is not None
            row.expires_at = datetime.now(UTC) - timedelta(seconds=5)
            session.commit()
        assert audit.purge_expired_idempotency_keys() == 1
        with Session(engine) as session:
            assert session.query(ImpactRunRow).count() == 1
            assert session.get(ImpactRunIdempotencyRow, ("POST:/impact-runs", "key-fence-1")) is None
    finally:
        engine.dispose()


def test_acquire_impact_run_idempotency_succeeds_when_insert_rowcount_is_minus_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.engine import CursorResult

    orig_rowcount = CursorResult.rowcount

    def _rowcount_minus_one_for_insert(self: CursorResult[object]) -> int:
        if self.context.isinsert:
            return -1
        return int(orig_rowcount.__get__(self, CursorResult))

    monkeypatch.setattr(CursorResult, "rowcount", property(_rowcount_minus_one_for_insert))

    engine = create_db_engine(f"sqlite:///{tmp_path / 'idem_returning.db'}")
    try:
        init_schema(engine)
        audit = PostgresAuditStore(engine)
        claim, replay = audit.acquire_impact_run_idempotency(
            scope="POST:/impact-runs",
            idempotency_key="returning-key-1",
            request_hash="c" * 64,
        )
        assert claim is not None and replay is None
        with pytest.raises(IdempotencyInProgressError):
            audit.acquire_impact_run_idempotency(
                scope="POST:/impact-runs",
                idempotency_key="returning-key-1",
                request_hash="c" * 64,
            )
    finally:
        engine.dispose()


def test_build_reconciliation_invariants_active_protection_and_verified_evidence(db_engine: Engine) -> None:
    from datetime import UTC, datetime, timedelta

    manifest, report = frozen()
    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    builds = PostgresBuildStore(db_engine)
    build_id = f"{manifest.manifest_id}/0.1.0"
    valid_checksum = "sha256:" + ("b" * 64)

    # Disjoint advisory lock namespace check
    bkey = build_advisory_lock_key(build_id)
    assert bkey < -(1 << 62) and bkey != eco_advisory_lock_key("ECO-1042@A") and bkey != _LINK_REVIEWS_HWM_LOCK_KEY

    # 1. Rule A: Active LOADING build without Neo4j node or with Neo4j LOADING must NOT be marked FAILED
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    assert builds.reconcile_build(build_id, None) == "ACTIVE_LOADING"
    row = builds.get_build(build_id)
    assert row is not None and row.state == "LOADING"

    assert builds.reconcile_build(build_id, {"build_id": build_id, "state": "LOADING"}) == "ACTIVE_LOADING"
    row = builds.get_build(build_id)
    assert row is not None and row.state == "LOADING"

    # Explicit stale_after policy marks legitimately old LOADING builds FAILED when Neo4j has no COMPLETE build
    stale_row_future_now = datetime.now(UTC) + timedelta(minutes=30)
    assert (
        builds.reconcile_build(
            build_id,
            None,
            stale_after=timedelta(minutes=15),
            now=stale_row_future_now,
        )
        == "STALE_MARKED_FAILED"
    )
    row = builds.get_build(build_id)
    assert row is not None and row.state == "FAILED"

    # 2. Rule D: FAILED build cannot be promoted even with Neo4j COMPLETE + verified evidence
    with pytest.raises(BuildFailedError):
        builds.reconcile_build(
            build_id,
            {
                "build_id": build_id,
                "manifest_id": manifest.manifest_id,
                "loader_version": "0.1.0",
                "state": "COMPLETE",
                "checksum": valid_checksum,
                "node_count": 58,
                "rel_count": 137,
            },
            verified_evidence=VerifiedBuildEvidence(
                build_id=build_id,
                manifest_id=manifest.manifest_id,
                loader_version="0.1.0",
                checksum=valid_checksum,
                node_count=58,
                rel_count=137,
            ),
        )
    assert builds.get_build(build_id).state == "FAILED"  # type: ignore[union-attr]

    # Reset explicitly via start_build (allowed for FAILED, not COMPLETE) -> LOADING
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")

    # 3. Rule D: LOADING + Neo4j COMPLETE WITHOUT verified_evidence must NEVER promote to COMPLETE
    with pytest.raises(BuildConflictError):
        builds.reconcile_build(
            build_id,
            {
                "build_id": build_id,
                "manifest_id": manifest.manifest_id,
                "loader_version": "0.1.0",
                "state": "COMPLETE",
                "checksum": valid_checksum,
                "node_count": 58,
                "rel_count": 137,
            },
            verified_evidence=None,
        )
    assert builds.get_build(build_id).state == "LOADING"  # type: ignore[union-attr]

    # Malformed / wrong-manifest evidence or props rejected
    with pytest.raises(BuildConflictError):
        builds.reconcile_build(
            build_id,
            {
                "build_id": build_id,
                "manifest_id": "MAN-0000000000000000",
                "loader_version": "0.1.0",
                "state": "COMPLETE",
                "checksum": valid_checksum,
                "node_count": 58,
                "rel_count": 137,
            },
            verified_evidence=VerifiedBuildEvidence(
                build_id=build_id,
                manifest_id=manifest.manifest_id,
                loader_version="0.1.0",
                checksum=valid_checksum,
                node_count=58,
                rel_count=137,
            ),
        )
    assert builds.get_build(build_id).state == "FAILED"  # wrong manifest drift on LOADING marks FAILED

    # Promote legitimately with matching verified evidence -> COMPLETE
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    assert (
        builds.reconcile_build(
            build_id,
            {
                "build_id": build_id,
                "manifest_id": manifest.manifest_id,
                "loader_version": "0.1.0",
                "state": "COMPLETE",
                "checksum": valid_checksum,
                "node_count": 58,
                "rel_count": 137,
            },
            verified_evidence=VerifiedBuildEvidence(
                build_id=build_id,
                manifest_id=manifest.manifest_id,
                loader_version="0.1.0",
                checksum=valid_checksum,
                node_count=58,
                rel_count=137,
            ),
        )
        == "REPAIRED_PG_COMPLETE"
    )

    # 4. Rule C: Historical COMPLETE build referenced by an ImpactRun must NEVER be downgraded or overwritten
    audit = PostgresAuditStore(db_engine)
    audit.save_impact_run(
        {
            "run_id": "RUN-hist-1",
            "manifest_id": manifest.manifest_id,
            "eco_ref": "ECO-1042@A",
            "eco_content_hash": manifest.entry("ECO").sha256,
            "build_id": build_id,
            "graph_checksum": valid_checksum,
            "src_rules_version": "SRC-RULES 1.0.0",
            "impact_rules_version": "IMPACT-RULES 1.0.0",
            "status_high_water_mark": 0,
            "findings": [],
            "synthetic": True,
            "disclaimer": "Synthetic",
        }
    )
    with pytest.raises(BuildConflictError):
        builds.reconcile_build(build_id, None)
    with pytest.raises(BuildConflictError):
        builds.reconcile_build(
            build_id,
            {
                "build_id": build_id,
                "manifest_id": manifest.manifest_id,
                "loader_version": "0.1.0",
                "state": "COMPLETE",
                "checksum": "sha256:" + ("c" * 64),
                "node_count": 58,
                "rel_count": 137,
            },
        )
    with pytest.raises(BuildConflictError):
        builds.complete_build(build_id, "sha256:" + ("c" * 64), 58, 137)
    preserved = builds.get_build(build_id)
    assert preserved is not None and preserved.state == "COMPLETE" and preserved.checksum == valid_checksum
    assert issubclass(BuildInProgressError, BuildReconciliationError)


def test_build_store_pins_loader_version_strictly(db_engine: Engine) -> None:
    from datetime import UTC, datetime, timedelta

    manifest, report = frozen()
    PostgresManifestStore(db_engine).save_manifest(manifest, report=report)
    builds = PostgresBuildStore(db_engine)

    # Older build with newer completed_at must NOT be selected when current LOADER_VERSION is requested
    old_id = f"{manifest.manifest_id}/0.0.9"
    builds.start_build(old_id, manifest.manifest_id, "0.0.9")
    builds.complete_build(old_id, "sha256:" + ("d" * 64), 58, 137)
    with Session(db_engine) as session:
        old_row = session.get(GraphBuildRow, old_id)
        assert old_row is not None
        old_row.completed_at = datetime.now(UTC) + timedelta(hours=1)
        session.commit()

    assert builds.get_complete_build_for_manifest(manifest.manifest_id, loader_version=LOADER_VERSION) is None
    assert builds.get_build_for_manifest_and_loader(manifest.manifest_id, loader_version=LOADER_VERSION) is None
    assert len(builds.list_builds_for_manifest(manifest.manifest_id)) == 1

    # Only the build matching LOADER_VERSION is eligible
    cur_id = f"{manifest.manifest_id}/{LOADER_VERSION}"
    builds.start_build(cur_id, manifest.manifest_id, LOADER_VERSION)
    builds.complete_build(cur_id, "sha256:" + ("e" * 64), 58, 137)
    selected = builds.get_complete_build_for_manifest(manifest.manifest_id, loader_version=LOADER_VERSION)
    assert selected is not None and selected.build_id == cur_id and selected.loader_version == LOADER_VERSION
