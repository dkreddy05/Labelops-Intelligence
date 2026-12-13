"""PostgreSQL + pgvector integration tests (run with ``uv run pytest -m postgres``)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier, Event, Lock, Thread

import pytest
from alembic.config import Config
from sqlalchemy import Engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from alembic import command
from app.config import Settings
from app.db.engine import APPEND_ONLY_TABLES, create_db_engine, init_schema
from app.db.models import (
    CcbDecisionRow,
    EcoLifecycleRow,
    FindingDecisionRow,
    ImpactFindingRow,
    ImpactRunIdempotencyRow,
    ImpactRunRow,
    LinkReviewRow,
)
from app.db.stores import (
    _LINK_REVIEWS_HWM_LOCK_KEY,
    BuildConflictError,
    IdempotencyConflictError,
    PostgresAuditStore,
    PostgresBuildStore,
    PostgresManifestStore,
    VerifiedBuildEvidence,
    WorkflowTransitionError,
)
from app.graph_loader.checksum import graph_checksum
from app.graph_loader.projection import project
from app.impact_engine.models import ValidatedChangeEvent
from app.impact_engine.service import ImpactPreconditionError, run_impact_assessment
from tests.support import DATA_ROOT, baseline, frozen
from tests.unit.test_impact_engine import _FakeNeo4jDriver

pytestmark = pytest.mark.postgres


def _safe_url(raw_url: str) -> str:
    return make_url(raw_url).render_as_string(hide_password=True)


def test_postgres_pgvector_and_append_only() -> None:
    settings = Settings.from_env()
    raw_url = settings.require_database_url()
    engine = create_db_engine(raw_url)
    try:
        init_schema(engine)
    except Exception as exc:  # noqa: BLE001
        engine.dispose()
        pytest.fail(
            f"PostgreSQL is not reachable at {_safe_url(raw_url)}: {exc}. "
            "Start it with `docker compose up -d postgres`.",
            pytrace=False,
        )

    try:
        with engine.connect() as conn:
            ext = conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'")).scalar()
            assert ext == "vector"

        manifest, report = frozen()
        manifest_store = PostgresManifestStore(engine)
        existed_before = manifest_store.get_manifest(manifest.manifest_id) is not None
        manifest_store.save_manifest(manifest, report=report)
        loaded = manifest_store.get_manifest(manifest.manifest_id)
        if not existed_before:
            assert loaded == manifest
        else:
            assert loaded is not None
            assert loaded.manifest_id == manifest.manifest_id
            assert loaded.entries == manifest.entries

        audit = PostgresAuditStore(engine)
        snap = audit.snapshot_link_reviews()
        assert snap.high_water_mark >= 0
    finally:
        engine.dispose()


def test_alembic_upgrade_head_on_clean_db_and_all_triggers() -> None:
    settings = Settings.from_env()
    raw_url = settings.require_database_url()
    admin_engine = create_db_engine(raw_url).execution_options(isolation_level="AUTOCOMMIT")
    temp_db = f"labelops_alembic_{uuid.uuid4().hex[:10]}"
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f"CREATE DATABASE {temp_db}"))
    except Exception as exc:  # noqa: BLE001
        admin_engine.dispose()
        pytest.fail(f"PostgreSQL is not reachable at {_safe_url(raw_url)}: {exc}", pytrace=False)

    backend_dir = Path(__file__).resolve().parents[2]
    temp_url_obj = make_url(raw_url).set(database=temp_db)
    temp_url = temp_url_obj.render_as_string(hide_password=False)
    temp_engine = create_db_engine(temp_url)

    try:
        cfg = Config(str(backend_dir / "alembic.ini"))
        cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        cfg.set_main_option("sqlalchemy.url", temp_url.replace("%", "%%"))
        command.upgrade(cfg, "head")
        command.check(cfg)

        with temp_engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert ver == "0002_impact_run_idempotency"
            ext = conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'")).scalar()
            assert ext == "vector"
            idem_exists = conn.execute(text("SELECT to_regclass('public.impact_run_idempotency')")).scalar()
            assert idem_exists == "impact_run_idempotency"
            triggers = {
                (r[0], r[1])
                for r in conn.execute(
                    text(
                        "SELECT event_object_table, trigger_name "
                        "FROM information_schema.triggers "
                        "WHERE trigger_schema = 'public'"
                    )
                ).fetchall()
            }
            for table in APPEND_ONLY_TABLES:
                assert (table, f"trg_{table}_no_update") in triggers

        # Seed 1 row in each of the 10 append-only tables and verify UPDATE + DELETE are blocked
        manifest, report = frozen()
        PostgresManifestStore(temp_engine).save_manifest(manifest, report=report)
        build_id = f"{manifest.manifest_id}/0.1.0"
        builds = PostgresBuildStore(temp_engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, "sha256:test", 58, 137)

        audit = PostgresAuditStore(temp_engine)
        audit.record_link_review(
            evidence_ref="LCS-CF3018@B#LE-014/DF-02",
            doc_ref="LCS-CF3018@B",
            previous_status="UNVERIFIED",
            new_status="VERIFIED",
            reviewer_id="USR-SYN-06",
            reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
            rationale="Alembic trigger check",
        )
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="PROPOSED",
            actor_id="USR-SYN-07",
            actor_role="MANUFACTURING_ENGINEER",
            rationale="Trigger test",
        )
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="UNDER_IMPACT_ASSESSMENT",
            actor_id="USR-SYN-03",
            actor_role="LABELING_LEAD",
            rationale="Trigger test assessment",
        )
        run_id = "RUN-trigger-test"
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
                "disclaimer": "SYNTHETIC — NOT REAL DATA",
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        audit.record_finding_decision(
            run_id=run_id,
            finding_id="FND-001",
            decision="ACCEPTED",
            decided_by_id="USR-SYN-03",
            decided_by_role="LABELING_LEAD",
            rationale="Trigger test",
        )
        audit.record_ccb_decision(
            eco_ref="ECO-1042@A",
            run_id=run_id,
            decision="APPROVED",
            decided_by_id="USR-SYN-08",
            decided_by_role="CCB_CHAIR",
            rationale="Trigger test",
        )
        audit.record_audit_event(
            event_type="TEST",
            actor_id="USR-SYN-03",
            actor_role="LABELING_LEAD",
            subject="ECO-1042@A",
            details={"ok": True},
        )

        mutation_checks = [
            ("manifests", "UPDATE manifests SET frozen_by = 'X'", "DELETE FROM manifests"),
            ("manifest_entries", "UPDATE manifest_entries SET doc_id = 'X'", "DELETE FROM manifest_entries"),
            ("validation_reports", "UPDATE validation_reports SET error_count = 9", "DELETE FROM validation_reports"),
            ("link_reviews", "UPDATE link_reviews SET new_status = 'REJECTED'", "DELETE FROM link_reviews"),
            ("eco_lifecycle", "UPDATE eco_lifecycle SET to_state = 'CANCELLED'", "DELETE FROM eco_lifecycle"),
            ("ccb_decisions", "UPDATE ccb_decisions SET decision = 'REJECTED'", "DELETE FROM ccb_decisions"),
            ("impact_runs", "UPDATE impact_runs SET disclaimer = 'X'", "DELETE FROM impact_runs"),
            ("impact_findings", "UPDATE impact_findings SET classification = 'X'", "DELETE FROM impact_findings"),
            ("finding_decisions", "UPDATE finding_decisions SET decision = 'DISPUTED'", "DELETE FROM finding_decisions"),
            ("audit_events", "UPDATE audit_events SET event_type = 'X'", "DELETE FROM audit_events"),
        ]
        for table, upd_sql, del_sql in mutation_checks:
            for stmt in (upd_sql, del_sql):
                with pytest.raises(DBAPIError, match="append-only"):
                    with temp_engine.begin() as conn:
                        conn.execute(text(stmt))
            with temp_engine.connect() as conn:
                assert (conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() or 0) >= 1
    finally:
        temp_engine.dispose()
        try:
            with admin_engine.connect() as conn:
                conn.execute(text(f"DROP DATABASE IF EXISTS {temp_db} WITH (FORCE)"))
        finally:
            admin_engine.dispose()


@contextmanager
def _isolated_pg_db() -> Iterator[tuple[str, Engine]]:
    settings = Settings.from_env()
    raw_url = settings.require_database_url()
    admin_engine = create_db_engine(raw_url).execution_options(isolation_level="AUTOCOMMIT")
    temp_db = f"labelops_conc_{uuid.uuid4().hex[:10]}"
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f"CREATE DATABASE {temp_db}"))
    except Exception as exc:  # noqa: BLE001
        admin_engine.dispose()
        pytest.fail(f"PostgreSQL is not reachable at {_safe_url(raw_url)}: {exc}", pytrace=False)

    backend_dir = Path(__file__).resolve().parents[2]
    temp_url = make_url(raw_url).set(database=temp_db).render_as_string(hide_password=False)
    engine = create_db_engine(temp_url)
    try:
        cfg = Config(str(backend_dir / "alembic.ini"))
        cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        cfg.set_main_option("sqlalchemy.url", temp_url.replace("%", "%%"))
        command.upgrade(cfg, "head")
        yield temp_url, engine
    finally:
        engine.dispose()
        try:
            with admin_engine.connect() as conn:
                conn.execute(text(f"DROP DATABASE IF EXISTS {temp_db} WITH (FORCE)"))
        finally:
            admin_engine.dispose()


def test_pg_hwm_sequence_gap_race_three_independent_connections() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        w1_engine = create_db_engine(temp_url)
        w2_engine = create_db_engine(temp_url)
        r3_engine = create_db_engine(temp_url)
        t2: Thread | None = None
        try:
            w2_started = Event()
            w2_finished = Event()
            w2_errors: list[BaseException] = []
            w2_row_id: list[int] = []

            # Connection 1: acquire the exact HWM advisory lock, allocate sequence review_id #1, hold before commit
            with w1_engine.connect() as conn1:
                tx1 = conn1.begin()
                try:
                    conn1.execute(
                        text("SELECT pg_advisory_xact_lock(:key)"),
                        {"key": _LINK_REVIEWS_HWM_LOCK_KEY},
                    )
                    r1_id = int(
                        conn1.execute(
                            text(
                                "INSERT INTO link_reviews "
                                "(evidence_ref, doc_ref, previous_status, new_status, reviewer_id, reviewer_role, rationale, created_at) "
                                "VALUES (:er, :dr, :ps, :ns, :rid, :rrole, :rat, NOW()) RETURNING review_id"
                            ),
                            {
                                "er": "LCS-CF3018@B#LE-014/DF-02",
                                "dr": "LCS-CF3018@B",
                                "ps": "UNVERIFIED",
                                "ns": "VERIFIED",
                                "rid": "USR-SYN-06",
                                "rrole": "REGULATORY_AFFAIRS_SPECIALIST",
                                "rat": "Slow writer 1",
                            },
                        ).scalar_one()
                    )

                    # Connection 2: concurrent writer must block waiting on the HWM advisory lock
                    def _run_writer2() -> None:
                        w2_started.set()
                        try:
                            row = PostgresAuditStore(w2_engine).record_link_review(
                                evidence_ref="RTM-CF3018@A#ROW-011",
                                doc_ref="RTM-CF3018@A",
                                previous_status="VERIFIED",
                                new_status="UNVERIFIED",
                                reviewer_id="USR-SYN-06",
                                reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
                                rationale="Concurrent writer 2",
                            )
                            w2_row_id.append(row.review_id)
                        except BaseException as exc:  # noqa: BLE001
                            w2_errors.append(exc)
                        finally:
                            w2_finished.set()

                    t2 = Thread(target=_run_writer2)
                    t2.start()
                    assert w2_started.wait(timeout=5)
                    time.sleep(0.25)
                    assert not w2_finished.is_set(), (
                        "Writer 2 committed ahead of uncommitted Writer 1 (HWM gap possible)"
                    )

                    # Connection 3: REPEATABLE READ snapshot must NOT block behind Writer 1 and sees empty prefix
                    reader = PostgresAuditStore(r3_engine)
                    mid_snap = reader.snapshot_link_reviews()
                    assert mid_snap.high_water_mark == 0
                    assert mid_snap.reviews_by_ref == {}

                    # Commit Connection 1 -> Connection 2 unblocks and commits next
                    tx1.commit()
                finally:
                    if tx1.is_active:
                        tx1.rollback()
                    if t2 is not None:
                        t2.join(timeout=10)
            assert t2 is not None and not t2.is_alive()
            assert not w2_errors
            assert w2_row_id and w2_row_id[0] > r1_id

            # Final snapshot sees both committed rows up to HWM
            final_snap = PostgresAuditStore(r3_engine).snapshot_link_reviews()
            assert final_snap.high_water_mark == w2_row_id[0]
            assert final_snap.reviews_by_ref["LCS-CF3018@B#LE-014/DF-02"].review_id == r1_id
            assert final_snap.reviews_by_ref["RTM-CF3018@A#ROW-011"].review_id == w2_row_id[0]
        finally:
            w1_engine.dispose()
            w2_engine.dispose()
            r3_engine.dispose()


def test_pg_concurrent_link_review_writer_reader_stress() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        manifest, report = frozen()
        PostgresManifestStore(setup_engine).save_manifest(manifest, report=report)
        writer_engines = [create_db_engine(temp_url) for _ in range(4)]
        reader_engines = [create_db_engine(temp_url) for _ in range(2)]
        try:
            start_barrier = Barrier(6)
            writer_errors: list[BaseException] = []
            reader_errors: list[BaseException] = []
            snapshots: list[tuple[int, dict[str, tuple[int, str]]]] = []
            snap_lock = Lock()
            # 4 disjoint RTM rows (all initially VERIFIED), each writer drives a valid monotonic transition chain
            links = [
                ("RTM-CF3018@A#ROW-001", "RTM-CF3018@A", "VERIFIED"),
                ("RTM-CF3018@A#ROW-002", "RTM-CF3018@A", "VERIFIED"),
                ("RTM-CF3018@A#ROW-003", "RTM-CF3018@A", "VERIFIED"),
                ("RTM-CF3018@A#ROW-004", "RTM-CF3018@A", "VERIFIED"),
            ]

            def _writer(idx: int) -> None:
                store = PostgresAuditStore(writer_engines[idx])
                ev_ref, doc_ref, cur_status = links[idx]
                try:
                    start_barrier.wait(timeout=10)
                    for step in range(5):
                        next_status = "UNVERIFIED" if cur_status != "UNVERIFIED" else "REJECTED"
                        store.record_link_review(
                            evidence_ref=ev_ref,
                            doc_ref=doc_ref,
                            previous_status=cur_status,
                            new_status=next_status,
                            reviewer_id="USR-SYN-06",
                            reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
                            rationale=f"w{idx}-s{step}",
                        )
                        cur_status = next_status
                except BaseException as exc:  # noqa: BLE001
                    writer_errors.append(exc)

            def _reader(idx: int) -> None:
                store = PostgresAuditStore(reader_engines[idx])
                try:
                    start_barrier.wait(timeout=10)
                    for _ in range(15):
                        snap = store.snapshot_link_reviews()
                        entry = (
                            snap.high_water_mark,
                            {k: (v.review_id, v.new_status) for k, v in snap.reviews_by_ref.items()},
                        )
                        with snap_lock:
                            snapshots.append(entry)
                except BaseException as exc:  # noqa: BLE001
                    reader_errors.append(exc)

            threads = [Thread(target=_writer, args=(i,)) for i in range(4)] + [
                Thread(target=_reader, args=(i,)) for i in range(2)
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=20)
                assert not t.is_alive()

            assert not writer_errors
            assert not reader_errors
            assert len(snapshots) == 30

            # Replay every captured HWM against committed rows: ZERO late-committed rows <= hwm may appear!
            with Session(setup_engine) as session:
                all_rows = list(session.scalars(select(LinkReviewRow).order_by(LinkReviewRow.review_id.asc())))
                assert len(all_rows) == 20
                for hwm, seen in snapshots:
                    expected: dict[str, tuple[int, str]] = {}
                    for r in all_rows:
                        if r.review_id <= hwm:
                            expected[r.evidence_ref] = (r.review_id, r.new_status)
                    assert seen == expected, f"Sequence-gap inversion at hwm={hwm}: seen={seen}, replay={expected}"
        finally:
            for e in writer_engines + reader_engines:
                e.dispose()


def test_pg_concurrent_eco_transitions_exactly_one_succeeds() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        setup_store = PostgresAuditStore(setup_engine)
        setup_store.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="PROPOSED",
            actor_id="USR-SYN-07",
            actor_role="MANUFACTURING_ENGINEER",
            rationale="Raised ECO",
        )
        setup_store.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="UNDER_IMPACT_ASSESSMENT",
            actor_id="USR-SYN-03",
            actor_role="LABELING_LEAD",
            rationale="Assess ECO",
        )
        eng1 = create_db_engine(temp_url)
        eng2 = create_db_engine(temp_url)
        try:
            # Case A: Two mutually exclusive terminal exits from UNDER_IMPACT_ASSESSMENT
            barrier_a = Barrier(2)
            outcomes_a: list[str] = []
            errors_a: list[BaseException] = []

            def _exit_worker(engine: Engine, to_state: str) -> None:
                store = PostgresAuditStore(engine)
                try:
                    barrier_a.wait(timeout=10)
                    try:
                        store.record_eco_transition(
                            eco_ref="ECO-1042@A",
                            to_state=to_state,
                            actor_id="USR-SYN-08",
                            actor_role="CCB_CHAIR",
                            rationale=f"Concurrent {to_state}",
                        )
                        outcomes_a.append(f"OK:{to_state}")
                    except WorkflowTransitionError:
                        outcomes_a.append(f"CONFLICT:{to_state}")
                except BaseException as exc:  # noqa: BLE001
                    errors_a.append(exc)

            t1 = Thread(target=_exit_worker, args=(eng1, "REJECTED"))
            t2 = Thread(target=_exit_worker, args=(eng2, "CANCELLED"))
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)
            assert not t1.is_alive() and not t2.is_alive()
            assert not errors_a

            assert len([o for o in outcomes_a if o.startswith("OK:")]) == 1
            assert len([o for o in outcomes_a if o.startswith("CONFLICT:")]) == 1

            # Case B: Two concurrent initial None -> PROPOSED transitions on a new ECO
            barrier_b = Barrier(2)
            outcomes_b: list[str] = []
            errors_b: list[BaseException] = []

            def _init_worker(engine: Engine) -> None:
                store = PostgresAuditStore(engine)
                try:
                    barrier_b.wait(timeout=10)
                    try:
                        store.record_eco_transition(
                            eco_ref="ECO-9999@A",
                            to_state="PROPOSED",
                            actor_id="USR-SYN-07",
                            actor_role="MANUFACTURING_ENGINEER",
                            rationale="Concurrent initial propose",
                        )
                        outcomes_b.append("OK:PROPOSED")
                    except WorkflowTransitionError:
                        outcomes_b.append("CONFLICT:PROPOSED")
                except BaseException as exc:  # noqa: BLE001
                    errors_b.append(exc)

            p1 = Thread(target=_init_worker, args=(eng1,))
            p2 = Thread(target=_init_worker, args=(eng2,))
            p1.start()
            p2.start()
            p1.join(timeout=10)
            p2.join(timeout=10)
            assert not p1.is_alive() and not p2.is_alive()
            assert not errors_b

            assert outcomes_b.count("OK:PROPOSED") == 1
            assert outcomes_b.count("CONFLICT:PROPOSED") == 1

            with Session(setup_engine) as session:
                rows_a = list(
                    session.scalars(
                        select(EcoLifecycleRow)
                        .where(EcoLifecycleRow.eco_ref == "ECO-1042@A")
                        .order_by(EcoLifecycleRow.transition_id.asc())
                    )
                )
                assert len(rows_a) == 3
                assert rows_a[2].from_state == "UNDER_IMPACT_ASSESSMENT"
                rows_b = list(
                    session.scalars(
                        select(EcoLifecycleRow).where(EcoLifecycleRow.eco_ref == "ECO-9999@A")
                    )
                )
                assert len(rows_b) == 1
                assert rows_b[0].from_state is None and rows_b[0].to_state == "PROPOSED"
        finally:
            eng1.dispose()
            eng2.dispose()


def test_pg_eco_cancelled_during_neo4j_traversal_rejects_impact_run() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        cancel_engine = create_db_engine(temp_url)
        try:
            manifest, report = frozen()
            docs = baseline()
            model = project(docs, manifest)
            checksum = graph_checksum(model.nodes, model.rels)
            build_id = f"{manifest.manifest_id}/0.1.0"

            PostgresManifestStore(setup_engine).save_manifest(manifest, report=report)
            builds = PostgresBuildStore(setup_engine)
            builds.start_build(build_id, manifest.manifest_id, "0.1.0")
            builds.complete_build(build_id, checksum, 58, 137)

            audit = PostgresAuditStore(setup_engine)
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

            def _cancel_from_other_conn() -> None:
                # Runs on an independent PG connection during Neo4j traversal; must NOT block or deadlock!
                PostgresAuditStore(cancel_engine).record_eco_transition(
                    eco_ref="ECO-1042@A",
                    to_state="CANCELLED",
                    actor_id="USR-SYN-07",
                    actor_role="MANUFACTURING_ENGINEER",
                    rationale="Cancelled concurrently during Neo4j traversal",
                )

            drv = _FakeNeo4jDriver(build_id, checksum, model, on_traverse=_cancel_from_other_conn)
            event = ValidatedChangeEvent(
                eco_ref=manifest.entry("ECO").doc_ref,
                eco_content_hash=manifest.entry("ECO").sha256,
                manifest_id=manifest.manifest_id,
            )
            with pytest.raises(ImpactPreconditionError, match="CANCELLED"):
                run_impact_assessment(
                    event=event,
                    db_engine=setup_engine,
                    neo4j_driver=drv,  # type: ignore[arg-type]
                    data_root=DATA_ROOT,
                    run_id="RUN-pg-cancel-race",
                )

            with Session(setup_engine) as session:
                assert session.query(ImpactRunRow).count() == 0
                assert session.query(ImpactFindingRow).count() == 0
        finally:
            cancel_engine.dispose()


def test_pg_concurrent_decision_operations_preserve_lifecycle_invariants() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        manifest, report = frozen()
        PostgresManifestStore(setup_engine).save_manifest(manifest, report=report)
        build_id = f"{manifest.manifest_id}/0.1.0"
        builds = PostgresBuildStore(setup_engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, "sha256:test", 58, 137)

        audit = PostgresAuditStore(setup_engine)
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
        run_id = "RUN-conc-decisions"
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

        # Thread 1 records CCB decision; Thread 2 records finding decision; Thread 3 cancels ECO
        e1, e2, e3 = create_db_engine(temp_url), create_db_engine(temp_url), create_db_engine(temp_url)
        try:
            barrier = Barrier(3)
            events: list[str] = []
            thread_errors: list[BaseException] = []

            def _ccb() -> None:
                try:
                    barrier.wait(timeout=10)
                    try:
                        PostgresAuditStore(e1).record_ccb_decision(
                            eco_ref="ECO-1042@A",
                            run_id=run_id,
                            decision="APPROVED",
                            decided_by_id="USR-SYN-08",
                            decided_by_role="CCB_CHAIR",
                            rationale="Approve ECO",
                        )
                        events.append("CCB:OK")
                    except WorkflowTransitionError:
                        events.append("CCB:REJECTED")
                except BaseException as exc:  # noqa: BLE001
                    thread_errors.append(exc)

            def _finding() -> None:
                try:
                    barrier.wait(timeout=10)
                    try:
                        PostgresAuditStore(e2).record_finding_decision(
                            run_id=run_id,
                            finding_id="FND-001",
                            decision="ACCEPTED",
                            decided_by_id="USR-SYN-03",
                            decided_by_role="LABELING_LEAD",
                            rationale="Accept finding",
                        )
                        events.append("FND:OK")
                    except WorkflowTransitionError:
                        events.append("FND:REJECTED")
                except BaseException as exc:  # noqa: BLE001
                    thread_errors.append(exc)

            def _cancel() -> None:
                try:
                    barrier.wait(timeout=10)
                    PostgresAuditStore(e3).record_eco_transition(
                        eco_ref="ECO-1042@A",
                        to_state="CANCELLED",
                        actor_id="USR-SYN-07",
                        actor_role="MANUFACTURING_ENGINEER",
                        rationale="Cancel concurrently",
                    )
                    events.append("CANCEL:OK")
                except BaseException as exc:  # noqa: BLE001
                    thread_errors.append(exc)

            threads = [Thread(target=_ccb), Thread(target=_finding), Thread(target=_cancel)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)
                assert not t.is_alive()

            assert not thread_errors
            assert len(events) == 3
            assert "CANCEL:OK" in events
            assert "CCB:OK" in events or "CCB:REJECTED" in events
            assert "FND:OK" in events or "FND:REJECTED" in events
            assert audit.current_eco_state("ECO-1042@A") == "CANCELLED"
            # Post-CANCELLED decisions MUST always be rejected with 0 additional rows
            with pytest.raises(WorkflowTransitionError):
                audit.record_ccb_decision(
                    eco_ref="ECO-1042@A",
                    run_id=run_id,
                    decision="APPROVED",
                    decided_by_id="USR-SYN-08",
                    decided_by_role="CCB_CHAIR",
                    rationale="After cancel",
                )
            with pytest.raises(WorkflowTransitionError):
                audit.record_finding_decision(
                    run_id=run_id,
                    finding_id="FND-001",
                    decision="ACCEPTED",
                    decided_by_id="USR-SYN-03",
                    decided_by_role="LABELING_LEAD",
                    rationale="After cancel",
                )
            with Session(setup_engine) as session:
                ccb_count = session.query(CcbDecisionRow).count()
                fnd_count = session.query(FindingDecisionRow).count()
                assert ccb_count == (1 if "CCB:OK" in events else 0)
                assert fnd_count == (1 if "FND:OK" in events else 0)
        finally:
            e1.dispose()
            e2.dispose()
            e3.dispose()


def test_pg_concurrent_duplicate_link_review_rejected_under_hwm_lock() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        manifest, report = frozen()
        PostgresManifestStore(setup_engine).save_manifest(manifest, report=report)
        e1 = create_db_engine(temp_url)
        e2 = create_db_engine(temp_url)
        try:
            barrier = Barrier(2)
            outcomes: list[str] = []
            errors: list[BaseException] = []

            def _worker(engine: Engine, target: str) -> None:
                try:
                    barrier.wait(timeout=10)
                    try:
                        PostgresAuditStore(engine).record_link_review(
                            evidence_ref="LCS-CF3018@B#LE-014/DF-02",
                            doc_ref="LCS-CF3018@B",
                            previous_status="UNVERIFIED",
                            new_status=target,
                            reviewer_id="USR-SYN-06",
                            reviewer_role="REGULATORY_AFFAIRS_SPECIALIST",
                            rationale=f"Concurrent transition to {target}",
                            expected_initial_status="UNVERIFIED",
                        )
                        outcomes.append(f"OK:{target}")
                    except WorkflowTransitionError:
                        outcomes.append(f"CONFLICT:{target}")
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            t1 = Thread(target=_worker, args=(e1, "VERIFIED"))
            t2 = Thread(target=_worker, args=(e2, "REJECTED"))
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)

            assert not t1.is_alive() and not t2.is_alive()
            assert not errors
            assert len([o for o in outcomes if o.startswith("OK:")]) == 1
            assert len([o for o in outcomes if o.startswith("CONFLICT:")]) == 1
            with Session(setup_engine) as session:
                rows = list(
                    session.scalars(
                        select(LinkReviewRow).where(LinkReviewRow.evidence_ref == "LCS-CF3018@B#LE-014/DF-02")
                    )
                )
                assert len(rows) == 1
                snap = PostgresAuditStore(setup_engine).snapshot_link_reviews(["LCS-CF3018@B#LE-014/DF-02"])
                assert snap.high_water_mark == rows[0].review_id
                assert snap.reviews_by_ref["LCS-CF3018@B#LE-014/DF-02"].new_status == rows[0].new_status
        finally:
            e1.dispose()
            e2.dispose()


def test_pg_alembic_0001_upgrade_to_0002_and_check() -> None:
    settings = Settings.from_env()
    raw_url = settings.require_database_url()
    admin_engine = create_db_engine(raw_url).execution_options(isolation_level="AUTOCOMMIT")
    temp_db = f"labelops_mig_{uuid.uuid4().hex[:10]}"
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f"CREATE DATABASE {temp_db}"))
    except Exception as exc:  # noqa: BLE001
        admin_engine.dispose()
        pytest.fail(f"PostgreSQL is not reachable at {_safe_url(raw_url)}: {exc}", pytrace=False)

    backend_dir = Path(__file__).resolve().parents[2]
    temp_url = make_url(raw_url).set(database=temp_db).render_as_string(hide_password=False)
    engine = create_db_engine(temp_url)
    try:
        cfg = Config(str(backend_dir / "alembic.ini"))
        cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        cfg.set_main_option("sqlalchemy.url", temp_url.replace("%", "%%"))

        # 1. Clean DB upgrading to 0001 must create ONLY the 12 historical tables (not impact_run_idempotency)
        command.upgrade(cfg, "0001_initial_schema")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0001_initial_schema"
            assert conn.execute(text("SELECT to_regclass('public.manifests')")).scalar() == "manifests"
            assert conn.execute(text("SELECT to_regclass('public.impact_run_idempotency')")).scalar() is None

        # 2. Upgrading existing 0001 -> head creates impact_run_idempotency cleanly and passes alembic check
        command.upgrade(cfg, "head")
        command.check(cfg)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0002_impact_run_idempotency"
            assert conn.execute(text("SELECT to_regclass('public.impact_run_idempotency')")).scalar() == "impact_run_idempotency"
    finally:
        engine.dispose()
        try:
            with admin_engine.connect() as conn:
                conn.execute(text(f"DROP DATABASE IF EXISTS {temp_db} WITH (FORCE)"))
        finally:
            admin_engine.dispose()


def test_pg_concurrent_impact_run_idempotency_and_fencing() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        manifest, report = frozen()
        docs = baseline()
        model = project(docs, manifest)
        checksum = graph_checksum(model.nodes, model.rels)
        build_id = f"{manifest.manifest_id}/0.1.0"

        PostgresManifestStore(setup_engine).save_manifest(manifest, report=report)
        builds = PostgresBuildStore(setup_engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, checksum, 58, 137)

        audit = PostgresAuditStore(setup_engine)
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="PROPOSED",
            actor_id="USR-SYN-07",
            actor_role="MANUFACTURING_ENGINEER",
            rationale="Concurrency idempotency setup",
        )
        audit.record_eco_transition(
            eco_ref="ECO-1042@A",
            to_state="UNDER_IMPACT_ASSESSMENT",
            actor_id="USR-SYN-03",
            actor_role="LABELING_LEAD",
            rationale="Concurrency idempotency setup",
        )

        event = ValidatedChangeEvent(
            eco_ref="ECO-1042@A",
            eco_content_hash=manifest.entry("ECO").sha256,
            manifest_id=manifest.manifest_id,
        )
        drv = _FakeNeo4jDriver(build_id, checksum, model)

        e1 = create_db_engine(temp_url)
        e2 = create_db_engine(temp_url)
        try:
            barrier = Barrier(2)
            run_ids: list[str] = []
            conflicts: list[str] = []
            errors: list[BaseException] = []

            def _worker(engine: Engine) -> None:
                try:
                    barrier.wait(timeout=10)
                    try:
                        run = run_impact_assessment(
                            event=event,
                            db_engine=engine,
                            neo4j_driver=drv,  # type: ignore[arg-type]
                            data_root=DATA_ROOT,
                            idempotency_key="pg-conc-key-1",
                        )
                        run_ids.append(run.run_id)
                    except IdempotencyConflictError as exc:
                        conflicts.append(str(exc))
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            t1 = Thread(target=_worker, args=(e1,))
            t2 = Thread(target=_worker, args=(e2,))
            t1.start()
            t2.start()
            t1.join(timeout=15)
            t2.join(timeout=15)

            assert not t1.is_alive() and not t2.is_alive()
            assert not errors
            assert len(run_ids) >= 1 and len(set(run_ids)) == 1
            assert len(run_ids) + len(conflicts) == 2

            with Session(setup_engine) as session:
                assert session.query(ImpactRunRow).count() == 1
                idem = session.get(ImpactRunIdempotencyRow, ("POST:/impact-runs", "pg-conc-key-1"))
                assert idem is not None and idem.state == "COMPLETED" and idem.run_id == run_ids[0]

            # Same key + same payload replay returns exact original run_id with 1 row
            replay = run_impact_assessment(
                event=event,
                db_engine=e1,
                neo4j_driver=drv,  # type: ignore[arg-type]
                data_root=DATA_ROOT,
                idempotency_key="pg-conc-key-1",
            )
            assert replay.run_id == run_ids[0]

            # Same key + different payload conflicts cleanly
            bad_event = ValidatedChangeEvent(
                eco_ref="ECO-1042@A",
                eco_content_hash="f" * 64,
                manifest_id=manifest.manifest_id,
            )
            with pytest.raises(IdempotencyConflictError):
                run_impact_assessment(
                    event=bad_event,
                    db_engine=e1,
                    neo4j_driver=drv,  # type: ignore[arg-type]
                    data_root=DATA_ROOT,
                    idempotency_key="pg-conc-key-1",
                )

            # Lease expiry + stale claim_token fencing + failure release on live PostgreSQL
            from datetime import timedelta

            audit_pg1 = PostgresAuditStore(e1)
            audit_pg2 = PostgresAuditStore(e2)
            stale_claim, _ = audit_pg1.acquire_impact_run_idempotency(
                scope="POST:/impact-runs",
                idempotency_key="pg-lease-fence-1",
                request_hash=event.canonical_request_hash(),
                lease_seconds=60,
            )
            assert stale_claim is not None
            # Failure release + retry succeeds
            assert audit_pg1.release_impact_run_idempotency(stale_claim) is True

            stale_claim_2, _ = audit_pg1.acquire_impact_run_idempotency(
                scope="POST:/impact-runs",
                idempotency_key="pg-lease-fence-1",
                request_hash=event.canonical_request_hash(),
                lease_seconds=60,
            )
            assert stale_claim_2 is not None
            with Session(setup_engine) as session:
                row = session.get(ImpactRunIdempotencyRow, ("POST:/impact-runs", "pg-lease-fence-1"))
                assert row is not None
                row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=10)
                session.commit()

            winner_claim, _ = audit_pg2.acquire_impact_run_idempotency(
                scope="POST:/impact-runs",
                idempotency_key="pg-lease-fence-1",
                request_hash=event.canonical_request_hash(),
                lease_seconds=60,
            )
            assert winner_claim is not None and winner_claim.claim_token != stale_claim_2.claim_token
            # Old claim_token cannot persist an ImpactRunRow or release winner's claim
            assert audit_pg1.release_impact_run_idempotency(stale_claim_2) is False
            winner_run = run_impact_assessment(
                event=event,
                db_engine=e1,
                neo4j_driver=drv,  # type: ignore[arg-type]
                data_root=DATA_ROOT,
                idempotency_key="pg-conc-key-1",
            )
            with pytest.raises(IdempotencyConflictError):
                audit_pg1.save_impact_run(
                    {**winner_run.model_dump(mode="json"), "run_id": "RUN-pg-stale-loser"},
                    require_eco_state="UNDER_IMPACT_ASSESSMENT",
                    idempotency_claim=stale_claim_2,
                )
            saved_winner = audit_pg2.save_impact_run(
                {**winner_run.model_dump(mode="json"), "run_id": "RUN-pg-winner"},
                require_eco_state="UNDER_IMPACT_ASSESSMENT",
                idempotency_claim=winner_claim,
            )
            assert saved_winner.run_id == "RUN-pg-winner"
        finally:
            e1.dispose()
            e2.dispose()


def test_pg_concurrent_build_reconciliation_and_complete_protection() -> None:
    with _isolated_pg_db() as (temp_url, setup_engine):
        manifest, report = frozen()
        docs = baseline()
        model = project(docs, manifest)
        checksum = graph_checksum(model.nodes, model.rels)
        build_id = f"{manifest.manifest_id}/0.1.0"

        PostgresManifestStore(setup_engine).save_manifest(manifest, report=report)
        PostgresBuildStore(setup_engine).start_build(build_id, manifest.manifest_id, "0.1.0")

        neo_props = {
            "build_id": build_id,
            "manifest_id": manifest.manifest_id,
            "loader_version": "0.1.0",
            "state": "COMPLETE",
            "checksum": checksum,
            "node_count": 58,
            "rel_count": 137,
        }
        evidence = VerifiedBuildEvidence(
            build_id=build_id,
            manifest_id=manifest.manifest_id,
            loader_version="0.1.0",
            checksum=checksum,
            node_count=58,
            rel_count=137,
        )

        e1 = create_db_engine(temp_url)
        e2 = create_db_engine(temp_url)
        try:
            barrier = Barrier(2)
            outcomes: list[str] = []
            errors: list[BaseException] = []

            def _worker(engine: Engine) -> None:
                try:
                    barrier.wait(timeout=10)
                    outcomes.append(
                        PostgresBuildStore(engine).reconcile_build(
                            build_id, neo_props, verified_evidence=evidence
                        )
                    )
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            t1 = Thread(target=_worker, args=(e1,))
            t2 = Thread(target=_worker, args=(e2,))
            t1.start()
            t2.start()
            t1.join(timeout=15)
            t2.join(timeout=15)

            assert not t1.is_alive() and not t2.is_alive()
            assert not errors
            assert sorted(outcomes) == ["CONSISTENT", "REPAIRED_PG_COMPLETE"]

            # Historical COMPLETE referenced by ImpactRun cannot be mutated on missing/drifted Neo4j
            PostgresAuditStore(setup_engine).save_impact_run(
                {
                    "run_id": "RUN-pg-hist-1",
                    "manifest_id": manifest.manifest_id,
                    "eco_ref": "ECO-1042@A",
                    "eco_content_hash": manifest.entry("ECO").sha256,
                    "build_id": build_id,
                    "graph_checksum": checksum,
                    "src_rules_version": "SRC-RULES 1.0.0",
                    "impact_rules_version": "IMPACT-RULES 1.0.0",
                    "status_high_water_mark": 0,
                    "findings": [],
                    "synthetic": True,
                    "disclaimer": "Synthetic",
                }
            )
            with pytest.raises(BuildConflictError):
                PostgresBuildStore(e1).reconcile_build(build_id, None)
            final_row = PostgresBuildStore(setup_engine).get_build(build_id)
            assert final_row is not None and final_row.state == "COMPLETE"
        finally:
            e1.dispose()
            e2.dispose()
