"""FastAPI contract, disclaimer, immutability, and write-separation tests (Phase 10)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi import WebSocket
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.main import create_app
from app.db.engine import create_db_engine, init_schema
from app.db.models import (
    AuditEventRow,
    CcbDecisionRow,
    EcoLifecycleRow,
    FindingDecisionRow,
    ImpactRunRow,
    LinkReviewRow,
    ManifestRow,
)
from app.db.stores import PostgresBuildStore
from app.graph_loader.checksum import graph_checksum
from app.graph_loader.projection import project
from app.impact_engine.models import DISCLAIMER
from tests.support import DATA_ROOT, baseline, copy_data_root, frozen, ps_c_payload
from tests.unit.test_impact_engine import _FakeNeo4jDriver


@pytest.fixture()
def api_client(tmp_path: Path) -> Iterator[tuple[TestClient, Engine]]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'api.db'}")
    try:
        init_schema(engine)

        manifest, _ = frozen()
        docs = baseline()
        model = project(docs, manifest)
        checksum = graph_checksum(model.nodes, model.rels)
        build_id = f"{manifest.manifest_id}/0.1.0"

        drv = _FakeNeo4jDriver(build_id, checksum, model)
        app = create_app(db_engine=engine, neo4j_driver=drv, data_root=DATA_ROOT)  # type: ignore[arg-type]
        yield TestClient(app), engine
    finally:
        engine.dispose()


def test_api_end_to_end_contract_immutability_and_w02_gate(api_client: tuple[TestClient, Engine]) -> None:
    client, engine = api_client
    manifest, _ = frozen()
    build_id = f"{manifest.manifest_id}/0.1.0"
    checksum = graph_checksum(*((lambda m: (m.nodes, m.rels))(project(baseline(), manifest))))

    # 1. Validate & freeze manifest
    val_resp = client.post("/source-docs/validate")
    assert val_resp.status_code == 200
    assert val_resp.json()["valid"] is True

    freeze_resp = client.post("/manifests/freeze", json={"frozen_by": "USR-SYN-03"})
    assert freeze_resp.status_code == 200
    assert freeze_resp.json()["manifest_id"] == manifest.manifest_id

    # Seed COMPLETE build record (simulating POST /graph/builds against live Neo4j)
    builds = PostgresBuildStore(engine)
    builds.start_build(build_id, manifest.manifest_id, "0.1.0")
    builds.complete_build(build_id, checksum, 58, 137)

    # 2. Transition ECO to UNDER_IMPACT_ASSESSMENT
    assert client.post(
        "/ecos/ECO-1042@A/transitions",
        json={
            "to_state": "PROPOSED",
            "actor_id": "USR-SYN-07",
            "actor_role": "MANUFACTURING_ENGINEER",
            "rationale": "Raise ECO",
        },
    ).status_code == 200
    assert client.post(
        "/ecos/ECO-1042@A/transitions",
        json={
            "to_state": "UNDER_IMPACT_ASSESSMENT",
            "actor_id": "USR-SYN-03",
            "actor_role": "LABELING_LEAD",
            "rationale": "Assess ECO",
        },
    ).status_code == 200

    # 3. Run Impact Engine & fetch immutable report + all module views
    run_resp = client.post(
        "/impact-runs",
        json={
            "eco_ref": "ECO-1042@A",
            "eco_content_hash": manifest.entry("ECO").sha256,
            "manifest_id": manifest.manifest_id,
        },
    )
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    run_id = run_data["run_id"]
    assert run_data["disclaimer"] == DISCLAIMER
    assert len(run_data["findings"]) == 4

    for mod in ("authoring", "compliance", "translation", "artwork", "workflow"):
        v_resp = client.get(f"/impact-runs/{run_id}/views/{mod}")
        assert v_resp.status_code == 200
        assert v_resp.json()["disclaimer"] == DISCLAIMER

    # 4. Non-human actor cannot record reviews or decisions (ADR-0002)
    ai_rev = client.post(
        "/reviews/links",
        json={
            "evidence_ref": "LCS-CF3018@B#LE-014/DF-02",
            "doc_ref": "LCS-CF3018@B",
            "previous_status": "UNVERIFIED",
            "new_status": "VERIFIED",
            "reviewer_id": "AI",
            "reviewer_role": "AI",
            "rationale": "Auto-approve",
        },
    )
    assert ai_rev.status_code == 403

    # 5. Historical report remains unchanged after a later human link review
    hum_rev = client.post(
        "/reviews/links",
        json={
            "evidence_ref": "LCS-CF3018@B#LE-014/DF-02",
            "doc_ref": "LCS-CF3018@B",
            "previous_status": "UNVERIFIED",
            "new_status": "REJECTED",
            "reviewer_id": "USR-SYN-06",
            "reviewer_role": "REGULATORY_AFFAIRS_SPECIALIST",
            "rationale": "Later review",
        },
    )
    assert hum_rev.status_code == 200
    after_resp = client.get(f"/impact-runs/{run_id}")
    assert after_resp.json() == run_data

    # 6. W-02 gate: cannot approve without human decisions on every finding + CCB decision
    ccb_resp = client.post(
        "/ecos/ECO-1042@A/ccb-decisions",
        json={
            "run_id": run_id,
            "decision": "APPROVED",
            "decided_by_id": "USR-SYN-08",
            "decided_by_role": "CCB_CHAIR",
            "rationale": "CCB approval",
        },
    )
    assert ccb_resp.status_code == 200
    ccb_id = ccb_resp.json()["decision_id"]

    blocked = client.post(
        "/ecos/ECO-1042@A/transitions",
        json={
            "to_state": "APPROVED",
            "actor_id": "USR-SYN-08",
            "actor_role": "CCB_CHAIR",
            "rationale": "Approve before deciding findings",
            "ccb_decision_id": ccb_id,
            "run_id": run_id,
        },
    )
    assert blocked.status_code == 409

    for finding in run_data["findings"]:
        d_resp = client.post(
            f"/impact-runs/{run_id}/decisions",
            json={
                "finding_id": finding["finding_id"],
                "decision": "ACCEPTED",
                "decided_by_id": "USR-SYN-03",
                "decided_by_role": "LABELING_LEAD",
                "rationale": "Reviewed finding",
            },
        )
        assert d_resp.status_code == 200

    approved = client.post(
        "/ecos/ECO-1042@A/transitions",
        json={
            "to_state": "APPROVED",
            "actor_id": "USR-SYN-08",
            "actor_role": "CCB_CHAIR",
            "rationale": "All findings decided",
            "ccb_decision_id": ccb_id,
            "run_id": run_id,
        },
    )
    assert approved.status_code == 200
    assert approved.json()["to_state"] == "APPROVED"


def test_api_returns_409_when_decisions_recorded_after_eco_cancelled(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'api_cancel.db'}")
    try:
        init_schema(engine)

        manifest, _ = frozen()
        docs = baseline()
        model = project(docs, manifest)
        checksum = graph_checksum(model.nodes, model.rels)
        build_id = f"{manifest.manifest_id}/0.1.0"

        drv = _FakeNeo4jDriver(build_id, checksum, model)
        client = TestClient(create_app(db_engine=engine, neo4j_driver=drv, data_root=DATA_ROOT))  # type: ignore[arg-type]

        assert client.post("/manifests/freeze", json={"frozen_by": "USR-SYN-03"}).status_code == 200
        builds = PostgresBuildStore(engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, checksum, 58, 137)

        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "PROPOSED",
                    "actor_id": "USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Raise ECO",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "UNDER_IMPACT_ASSESSMENT",
                    "actor_id": "USR-SYN-03",
                    "actor_role": "LABELING_LEAD",
                    "rationale": "Assess ECO",
                },
            ).status_code
            == 200
        )

        run_resp = client.post(
            "/impact-runs",
            json={
                "eco_ref": "ECO-1042@A",
                "eco_content_hash": manifest.entry("ECO").sha256,
                "manifest_id": manifest.manifest_id,
            },
        )
        assert run_resp.status_code == 200
        run_data = run_resp.json()
        run_id = run_data["run_id"]
        first_finding = run_data["findings"][0]["finding_id"]

        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "CANCELLED",
                    "actor_id": "USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Withdrawn",
                },
            ).status_code
            == 200
        )

        late_ccb = client.post(
            "/ecos/ECO-1042@A/ccb-decisions",
            json={
                "run_id": run_id,
                "decision": "APPROVED",
                "decided_by_id": "USR-SYN-08",
                "decided_by_role": "CCB_CHAIR",
                "rationale": "Late CCB decision",
            },
        )
        assert late_ccb.status_code == 409

        late_finding = client.post(
            f"/impact-runs/{run_id}/decisions",
            json={
                "finding_id": first_finding,
                "decision": "ACCEPTED",
                "decided_by_id": "USR-SYN-03",
                "decided_by_role": "LABELING_LEAD",
                "rationale": "Late finding decision",
            },
        )
        assert late_finding.status_code == 409

        with Session(engine) as session:
            assert session.query(ImpactRunRow).count() == 1
            assert session.query(CcbDecisionRow).count() == 0
            assert session.query(FindingDecisionRow).count() == 0
    finally:
        engine.dispose()


def test_api_enforces_ref_actor_rbac_pinned_ref_and_w05_implemented_gate(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    engine = create_db_engine(f"sqlite:///{tmp_path / 'api_gov.db'}")
    try:
        init_schema(engine)

        manifest, _ = frozen()
        docs = baseline()
        model = project(docs, manifest)
        checksum = graph_checksum(model.nodes, model.rels)
        build_id = f"{manifest.manifest_id}/0.1.0"

        drv = _FakeNeo4jDriver(build_id, checksum, model)
        client = TestClient(create_app(db_engine=engine, neo4j_driver=drv, data_root=data_root))  # type: ignore[arg-type]

        # Freeze rejects prohibited actors, whitespace bypasses, unknown users, and specialists without permission
        for bad_actor in ("AI", "SYSTEM", " USR-SYN-03 ", "   ", "USR-SYN-99", "USR-SYN-05"):
            assert client.post("/manifests/freeze", json={"frozen_by": bad_actor}).status_code == 403
        # Explicit frozen_by_role mismatch or unauthorized role -> 403
        assert (
            client.post(
                "/manifests/freeze",
                json={"frozen_by": "USR-SYN-03", "frozen_by_role": "CCB_MEMBER"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/manifests/freeze",
                json={"frozen_by": "USR-SYN-03", "frozen_by_role": "QUALITY"},
            ).status_code
            == 403
        )
        with Session(engine) as session:
            assert session.query(ManifestRow).count() == 0

        assert (
            client.post(
                "/manifests/freeze",
                json={"frozen_by": "USR-SYN-03", "frozen_by_role": "LABELING_LEAD"},
            ).status_code
            == 200
        )

        # Add newer REF-LABELOPS@B on disk after freezing MAN-ce8cb2aedaa7c8fa (which pins REF@A)
        ref_a = yaml.safe_load((data_root / "source-docs" / "REF-LABELOPS@A.yaml").read_text(encoding="utf-8"))
        ref_a["revision"] = "B"
        ref_a["supersedes"] = "REF-LABELOPS@A"
        ref_a["users"].append(
            {"user_id": "USR-SYN-99", "display_name": "Rogue", "roles": ["CCB_CHAIR"], "synthetic": True}
        )
        (data_root / "source-docs" / "REF-LABELOPS@B.yaml").write_text(yaml.safe_dump(ref_a), encoding="utf-8")

        # Seed build and advance ECO to UNDER_IMPACT_ASSESSMENT
        builds = PostgresBuildStore(engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, checksum, 58, 137)

        # Whitespace bypass & wrong-role / rogue-REF-B user must fail with 403
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "PROPOSED",
                    "actor_id": "USR-SYN-01",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Wrong user for role",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "PROPOSED",
                    "actor_id": "USR-SYN-99",
                    "actor_role": "CCB_CHAIR",
                    "rationale": "From unpinned REF@B",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "PROPOSED",
                    "actor_id": " USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Whitespace bypass",
                },
            ).status_code
            == 403
        )

        # Valid transitions & impact run
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "PROPOSED",
                    "actor_id": "USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Raise ECO",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "UNDER_IMPACT_ASSESSMENT",
                    "actor_id": "USR-SYN-03",
                    "actor_role": "LABELING_LEAD",
                    "rationale": "Start assessment",
                },
            ).status_code
            == 200
        )

        run_resp = client.post(
            "/impact-runs",
            json={
                "eco_ref": "ECO-1042@A",
                "eco_content_hash": manifest.entry("ECO").sha256,
                "manifest_id": manifest.manifest_id,
            },
        )
        assert run_resp.status_code == 200
        run_data = run_resp.json()
        run_id = run_data["run_id"]

        # Link review rejects whitespace/wrong role and zero rows inserted on 403
        assert (
            client.post(
                "/reviews/links",
                json={
                    "evidence_ref": "LCS-CF3018@B#LE-014/DF-02",
                    "doc_ref": "LCS-CF3018@B",
                    "previous_status": "UNVERIFIED",
                    "new_status": "VERIFIED",
                    "reviewer_id": "USR-SYN-07",
                    "reviewer_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Unauthorized role for link review",
                },
            ).status_code
            == 403
        )
        with Session(engine) as session:
            assert session.query(LinkReviewRow).count() == 0

        # Finding decision rejects unauthorized/rogue actor (403) then succeeds with LABELING_LEAD
        assert (
            client.post(
                f"/impact-runs/{run_id}/decisions",
                json={
                    "finding_id": run_data["findings"][0]["finding_id"],
                    "decision": "ACCEPTED",
                    "decided_by_id": "USR-SYN-99",
                    "decided_by_role": "CCB_CHAIR",
                    "rationale": "Rogue user from unpinned REF@B",
                },
            ).status_code
            == 403
        )
        for fnd in run_data["findings"]:
            assert (
                client.post(
                    f"/impact-runs/{run_id}/decisions",
                    json={
                        "finding_id": fnd["finding_id"],
                        "decision": "ACCEPTED",
                        "decided_by_id": "USR-SYN-03",
                        "decided_by_role": "LABELING_LEAD",
                        "rationale": "Approved finding",
                    },
                ).status_code
                == 200
            )

        # CCB decision rejects MANUFACTURING_ENGINEER & USR-SYN-02/CCB_CHAIR (403)
        assert (
            client.post(
                "/ecos/ECO-1042@A/ccb-decisions",
                json={
                    "run_id": run_id,
                    "decision": "APPROVED",
                    "decided_by_id": "USR-SYN-07",
                    "decided_by_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Not CCB",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/ecos/ECO-1042@A/ccb-decisions",
                json={
                    "run_id": run_id,
                    "decision": "APPROVED",
                    "decided_by_id": "USR-SYN-02",
                    "decided_by_role": "CCB_CHAIR",
                    "rationale": "USR-SYN-02 is CCB_MEMBER not CCB_CHAIR",
                },
            ).status_code
            == 403
        )

        ccb_ok = client.post(
            "/ecos/ECO-1042@A/ccb-decisions",
            json={
                "run_id": run_id,
                "decision": "APPROVED",
                "decided_by_id": "USR-SYN-08",
                "decided_by_role": "CCB_CHAIR",
                "rationale": "CCB approval",
            },
        )
        assert ccb_ok.status_code == 200
        ccb_id = ccb_ok.json()["decision_id"]

        # Transition APPROVED succeeds with USR-SYN-08 / CCB_CHAIR
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "APPROVED",
                    "actor_id": "USR-SYN-08",
                    "actor_role": "CCB_CHAIR",
                    "rationale": "Approve",
                    "ccb_decision_id": ccb_id,
                    "run_id": run_id,
                },
            ).status_code
            == 200
        )

        # W-05 blocks APPROVED -> IMPLEMENTED while PS-CF3018@C is missing or carries EO
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "IMPLEMENTED",
                    "actor_id": "USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "No PS@C yet",
                    "implemented_ps_ref": "PS-CF3018@C",
                },
            ).status_code
            == 409
        )

        # Write RELEASED PS-CF3018@C.yaml with RADIATION alongside PS-CF3018@B.yaml -> IMPLEMENTED succeeds!
        (data_root / "source-docs" / "PS-CF3018@C.yaml").write_text(
            yaml.safe_dump(ps_c_payload(), sort_keys=False),
            encoding="utf-8",
        )
        impl_resp = client.post(
            "/ecos/ECO-1042@A/transitions",
            json={
                "to_state": "IMPLEMENTED",
                "actor_id": "USR-SYN-07",
                "actor_role": "MANUFACTURING_ENGINEER",
                "rationale": "Released PS-CF3018@C",
                "implemented_ps_ref": "PS-CF3018@C",
            },
        )
        assert impl_resp.status_code == 200
        assert impl_resp.json()["to_state"] == "IMPLEMENTED"
        with Session(engine) as session:
            states = [
                r.to_state for r in session.query(EcoLifecycleRow).order_by(EcoLifecycleRow.transition_id).all()
            ]
            assert states == ["PROPOSED", "UNDER_IMPACT_ASSESSMENT", "APPROVED", "IMPLEMENTED"]
    finally:
        engine.dispose()


def test_api_refuses_ambiguous_unpinned_ref_revisions_without_glob_fallback(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    ref_a = yaml.safe_load((data_root / "source-docs" / "REF-LABELOPS@A.yaml").read_text(encoding="utf-8"))
    ref_a["revision"] = "B"
    ref_a["supersedes"] = "REF-LABELOPS@A"
    (data_root / "source-docs" / "REF-LABELOPS@B.yaml").write_text(yaml.safe_dump(ref_a), encoding="utf-8")

    engine = create_db_engine(f"sqlite:///{tmp_path / 'api_ambig_ref.db'}")
    try:
        init_schema(engine)
        manifest, _ = frozen()
        model = project(baseline(), manifest)
        drv = _FakeNeo4jDriver(f"{manifest.manifest_id}/0.1.0", graph_checksum(model.nodes, model.rels), model)
        client = TestClient(create_app(db_engine=engine, neo4j_driver=drv, data_root=data_root))  # type: ignore[arg-type]

        # With zero manifests in PG and two REF files on disk, API must refuse (409) instead of picking via glob()
        resp = client.post(
            "/ecos/ECO-1042@A/transitions",
            json={
                "to_state": "PROPOSED",
                "actor_id": "USR-SYN-07",
                "actor_role": "MANUFACTURING_ENGINEER",
                "rationale": "Should refuse ambiguous REF",
            },
        )
        assert resp.status_code == 409
        assert "unambiguous REF" in resp.json()["detail"]
    finally:
        engine.dispose()


def test_api_link_review_integrity_and_concurrent_optimistic_lock(tmp_path: Path) -> None:
    from threading import Barrier, Thread

    data_root = copy_data_root(tmp_path)
    db_url = f"sqlite:///{tmp_path / 'api_link_int.db'}"
    engine = create_db_engine(db_url)
    try:
        init_schema(engine)
        manifest, _ = frozen()
        model = project(baseline(), manifest)
        drv = _FakeNeo4jDriver(f"{manifest.manifest_id}/0.1.0", graph_checksum(model.nodes, model.rels), model)
        client = TestClient(create_app(db_engine=engine, neo4j_driver=drv, data_root=data_root))  # type: ignore[arg-type]

        assert client.post("/manifests/freeze", json={"frozen_by": "USR-SYN-03"}).status_code == 200

        base_body = {
            "evidence_ref": "LCS-CF3018@B#LE-014/DF-02",
            "doc_ref": "LCS-CF3018@B",
            "previous_status": "UNVERIFIED",
            "new_status": "VERIFIED",
            "reviewer_id": "USR-SYN-06",
            "reviewer_role": "REGULATORY_AFFAIRS_SPECIALIST",
            "rationale": "Integrity test",
        }

        # 1 & 2. Malformed EvidenceRef, trailing newline, missing locator, doc_ref mismatch, and no-op -> 422
        assert client.post("/reviews/links", json={**base_body, "evidence_ref": "LCS-CF3018@B"}).status_code == 422
        assert (
            client.post("/reviews/links", json={**base_body, "evidence_ref": "LCS-CF3018@B#LE-014/DF-02\n"}).status_code
            == 422
        )
        assert client.post("/reviews/links", json={**base_body, "evidence_ref": "bad-ref"}).status_code == 422
        assert client.post("/reviews/links", json={**base_body, "doc_ref": "RTM-CF3018@A"}).status_code == 422
        assert (
            client.post("/reviews/links", json={**base_body, "new_status": "UNVERIFIED"}).status_code == 422
        )

        # 3. Document or link not in manifest-pinned source documents -> 404
        assert (
            client.post(
                "/reviews/links",
                json={
                    **base_body,
                    "evidence_ref": "LCS-CF3018@C#LE-014/DF-02",
                    "doc_ref": "LCS-CF3018@C",
                },
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/reviews/links",
                json={**base_body, "evidence_ref": "LCS-CF3018@B#LE-999/DF-01"},
            ).status_code
            == 404
        )

        # 4. Initial previous_status mismatch against manifest document status -> 409
        assert (
            client.post(
                "/reviews/links",
                json={**base_body, "previous_status": "VERIFIED", "new_status": "REJECTED"},
            ).status_code
            == 409
        )

        # 6. All rejected attempts created ZERO audit, lifecycle, or review rows
        with Session(engine) as session:
            assert session.query(LinkReviewRow).count() == 0
            assert session.query(AuditEventRow).count() == 0
            assert session.query(EcoLifecycleRow).count() == 0

        # Concurrent submissions on the same evidence_ref with same previous_status:
        # exactly ONE wins (200) and ONE is rejected under the HWM lock (409)
        barrier = Barrier(2)
        statuses: list[int] = []
        errors: list[BaseException] = []

        def _post_review(new_status: str) -> None:
            local_engine = create_db_engine(db_url)
            try:
                local_client = TestClient(
                    create_app(db_engine=local_engine, neo4j_driver=drv, data_root=data_root)  # type: ignore[arg-type]
                )
                barrier.wait(timeout=5)
                resp = local_client.post("/reviews/links", json={**base_body, "new_status": new_status})
                statuses.append(resp.status_code)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                local_engine.dispose()

        t1 = Thread(target=_post_review, args=("VERIFIED",))
        t2 = Thread(target=_post_review, args=("REJECTED",))
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        assert not t1.is_alive() and not t2.is_alive()
        assert not errors
        assert sorted(statuses) == [200, 409]
        with Session(engine) as session:
            assert session.query(LinkReviewRow).count() == 1

        # Sequential RTM row progression + stale previous_status rejection (409)
        rtm_body = {
            "evidence_ref": "RTM-CF3018@A#ROW-011",
            "doc_ref": "RTM-CF3018@A",
            "previous_status": "VERIFIED",
            "new_status": "UNVERIFIED",
            "reviewer_id": "USR-SYN-06",
            "reviewer_role": "REGULATORY_AFFAIRS_SPECIALIST",
            "rationale": "Re-open trace row",
        }
        assert client.post("/reviews/links", json=rtm_body).status_code == 200
        assert client.post("/reviews/links", json={**rtm_body, "new_status": "REJECTED"}).status_code == 409
        assert (
            client.post(
                "/reviews/links",
                json={**rtm_body, "previous_status": "UNVERIFIED", "new_status": "REJECTED"},
            ).status_code
            == 200
        )
    finally:
        engine.dispose()


def test_api_impact_runs_idempotency_lifecycle_and_restart(tmp_path: Path) -> None:
    from threading import Barrier, Thread

    db_path = tmp_path / "api_idem.db"
    db_url = f"sqlite:///{db_path}"
    engine = create_db_engine(db_url)
    try:
        init_schema(engine)
        manifest, _ = frozen()
        model = project(baseline(), manifest)
        checksum = graph_checksum(model.nodes, model.rels)
        build_id = f"{manifest.manifest_id}/0.1.0"
        drv = _FakeNeo4jDriver(build_id, checksum, model)

        app = create_app(db_engine=engine, neo4j_driver=drv, data_root=DATA_ROOT)  # type: ignore[arg-type]
        client = TestClient(app)

        assert client.post("/manifests/freeze", json={"frozen_by": "USR-SYN-03"}).status_code == 200
        builds = PostgresBuildStore(engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        builds.complete_build(build_id, checksum, 58, 137)

        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "PROPOSED",
                    "actor_id": "USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Raise ECO",
                },
            ).status_code
            == 200
        )

        payload = {
            "eco_ref": "ECO-1042@A",
            "eco_content_hash": manifest.entry("ECO").sha256,
            "manifest_id": manifest.manifest_id,
        }

        # Invalid Idempotency-Key headers -> 422 and zero impact runs created
        for bad_key in ("", " ", " key", "key ", "bad\nkey", "x" * 129):
            assert client.post("/impact-runs", json=payload, headers={"Idempotency-Key": bad_key}).status_code == 422
        assert (
            client.post(
                "/impact-runs",
                json=payload,
                headers=[("Idempotency-Key", "k1"), ("Idempotency-Key", "k2")],
            ).status_code
            == 422
        )

        # Precondition failure (PROPOSED, not UNDER_IMPACT_ASSESSMENT) -> 409, claim released so retry works!
        assert (
            client.post("/impact-runs", json=payload, headers={"Idempotency-Key": "idem-retry-1"}).status_code == 409
        )

        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "UNDER_IMPACT_ASSESSMENT",
                    "actor_id": "USR-SYN-03",
                    "actor_role": "LABELING_LEAD",
                    "rationale": "Assess ECO",
                },
            ).status_code
            == 200
        )

        # Same key now succeeds after prior failure released the claim
        r1 = client.post("/impact-runs", json=payload, headers={"Idempotency-Key": "idem-retry-1"})
        assert r1.status_code == 200
        body1 = r1.json()

        # Retry with canonical whitespace differences in JSON body returns exact same run_id & payload
        r1_retry = client.post(
            "/impact-runs",
            content='{\n  "manifest_id" : "'
            + manifest.manifest_id
            + '", "eco_ref": "ECO-1042@A", "eco_content_hash": "'
            + manifest.entry("ECO").sha256
            + '" }',
            headers={"Content-Type": "application/json", "Idempotency-Key": "idem-retry-1"},
        )
        assert r1_retry.status_code == 200
        assert r1_retry.json() == body1

        # Same key with different payload -> 409 Conflict
        conflict_payload = {**payload, "eco_content_hash": "a" * 64}
        assert (
            client.post(
                "/impact-runs",
                json=conflict_payload,
                headers={"Idempotency-Key": "idem-retry-1"},
            ).status_code
            == 409
        )

        # Different key behaves independently -> creates new run_id
        r2 = client.post("/impact-runs", json=payload, headers={"Idempotency-Key": "idem-retry-2"})
        assert r2.status_code == 200
        assert r2.json()["run_id"] != body1["run_id"]

        # Concurrent requests using same Idempotency-Key must not create duplicate runs
        barrier = Barrier(2)
        statuses: list[int] = []
        run_ids: list[str] = []
        errors: list[BaseException] = []

        def _worker() -> None:
            local_eng = create_db_engine(db_url)
            try:
                local_client = TestClient(
                    create_app(db_engine=local_eng, neo4j_driver=drv, data_root=DATA_ROOT)  # type: ignore[arg-type]
                )
                barrier.wait(timeout=5)
                resp = local_client.post("/impact-runs", json=payload, headers={"Idempotency-Key": "idem-conc"})
                statuses.append(resp.status_code)
                if resp.status_code == 200:
                    run_ids.append(resp.json()["run_id"])
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                local_eng.dispose()

        t1 = Thread(target=_worker)
        t2 = Thread(target=_worker)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)
        assert not errors
        assert len(run_ids) >= 1 and len(set(run_ids)) == 1
        assert all(s in (200, 409) for s in statuses)

        with Session(engine) as session:
            assert session.query(ImpactRunRow).count() == 3

        # Restart simulation: brand-new Engine + create_app() replays persisted result even after ECO cancels
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "CANCELLED",
                    "actor_id": "USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Cancel after runs",
                },
            ).status_code
            == 200
        )

        restarted_engine = create_db_engine(db_url)
        try:
            restarted_client = TestClient(
                create_app(db_engine=restarted_engine, neo4j_driver=drv, data_root=DATA_ROOT)  # type: ignore[arg-type]
            )
            replayed = restarted_client.post(
                "/impact-runs", json=payload, headers={"Idempotency-Key": "idem-retry-1"}
            )
            assert replayed.status_code == 200
            assert replayed.json() == body1
        finally:
            restarted_engine.dispose()
    finally:
        engine.dispose()


def test_api_does_not_call_init_schema_on_startup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.api.main as api_main

    def _forbid_init_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("init_schema() must not be called automatically by API startup/get_deps")

    monkeypatch.setattr(api_main, "init_schema", _forbid_init_schema, raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'no_auto_init.db'}")
    monkeypatch.setenv("NEO4J_URI", "bolt://localhost:7687")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "test-password")

    pre_eng = create_db_engine(f"sqlite:///{tmp_path / 'no_auto_init.db'}")
    try:
        init_schema(pre_eng)
    finally:
        pre_eng.dispose()

    manifest, _ = frozen()
    model = project(baseline(), manifest)
    drv = _FakeNeo4jDriver(f"{manifest.manifest_id}/0.1.0", graph_checksum(model.nodes, model.rels), model)
    # Partial injection (db_engine omitted so get_deps() takes the Settings fallback branch)
    client = TestClient(api_main.create_app(neo4j_driver=drv, data_root=DATA_ROOT))  # type: ignore[arg-type]
    assert client.post("/source-docs/validate").status_code == 200


def test_api_build_reconciliation_on_builds_impact_candidates_and_gaps(tmp_path: Path) -> None:
    from neo4j.exceptions import AuthError, ServiceUnavailable

    db_url = f"sqlite:///{tmp_path / 'api_reconcile.db'}"
    engine = create_db_engine(db_url)
    try:
        init_schema(engine)
        manifest, _ = frozen()
        model = project(baseline(), manifest)
        checksum = graph_checksum(model.nodes, model.rels)
        build_id = f"{manifest.manifest_id}/0.1.0"

        class _ToggleDriver(_FakeNeo4jDriver):
            def __init__(self) -> None:
                super().__init__(build_id, checksum, model)
                self.mode = "valid"

            def execute_query(self, query: str, params: dict[str, Any] | None = None, **kwargs: Any) -> tuple:
                if self.mode == "unavailable":
                    raise ServiceUnavailable("neo4j offline")
                if self.mode == "timeout":
                    raise TimeoutError("neo4j query timed out")
                if self.mode == "auth":
                    raise AuthError("bad credentials")
                if self.mode == "missing" and "GraphBuild" in query:
                    return [], None, None
                if self.mode == "malformed" and "RETURN properties(b) AS props" in query:
                    return [
                        {
                            "props": {
                                "build_id": build_id,
                                "manifest_id": manifest.manifest_id,
                                "loader_version": "0.1.0",
                                "state": "COMPLETE",
                            }
                        }
                    ], None, None
                if self.mode == "loading" and "RETURN properties(b) AS props" in query:
                    return [
                        {
                            "props": {
                                "build_id": build_id,
                                "manifest_id": manifest.manifest_id,
                                "loader_version": "0.1.0",
                                "state": "LOADING",
                            }
                        }
                    ], None, None
                return super().execute_query(query, params, **kwargs)

        drv = _ToggleDriver()
        client = TestClient(create_app(db_engine=engine, neo4j_driver=drv, data_root=DATA_ROOT))  # type: ignore[arg-type]
        assert client.post("/manifests/freeze", json={"frozen_by": "USR-SYN-03"}).status_code == 200

        builds = PostgresBuildStore(engine)
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")

        # Active LOADING (Neo4j missing/loading) -> /candidates and /gaps return 409 without marking FAILED
        drv.mode = "missing"
        assert client.get(f"/graph/builds/{build_id}/candidates", params={"eco_key": "ECO-1042"}).status_code == 409
        assert client.get(f"/graph/builds/{build_id}/gaps").status_code == 409
        assert builds.get_build(build_id).state == "LOADING"  # type: ignore[union-attr]

        drv.mode = "loading"
        assert client.post("/graph/builds", json={"manifest_id": manifest.manifest_id}).status_code == 409
        assert builds.get_build(build_id).state == "LOADING"  # type: ignore[union-attr]

        # Neo4j connection/timeout/auth outages -> 503 Service Unavailable, PG state stays LOADING
        for outage in ("unavailable", "timeout", "auth"):
            drv.mode = outage
            assert client.get(f"/graph/builds/{build_id}/gaps").status_code == 503
            assert client.post("/graph/builds", json={"manifest_id": manifest.manifest_id}).status_code == 503
            assert builds.get_build(build_id).state == "LOADING"  # type: ignore[union-attr]

        # Malformed GraphBuild metadata marks LOADING build FAILED and returns 409
        drv.mode = "malformed"
        assert client.get(f"/graph/builds/{build_id}/candidates", params={"eco_key": "ECO-1042"}).status_code == 409
        assert builds.get_build(build_id).state == "FAILED"  # type: ignore[union-attr]

        # Start a fresh LOADING attempt, then verified Neo4j COMPLETE repairs PG LOADING -> COMPLETE
        builds.start_build(build_id, manifest.manifest_id, "0.1.0")
        drv.mode = "valid"
        drv.build_queries = 0
        cand_resp = client.get(f"/graph/builds/{build_id}/candidates", params={"eco_key": "ECO-1042"})
        assert cand_resp.status_code == 200
        assert drv.build_queries == 1
        assert builds.get_build(build_id).state == "COMPLETE"  # type: ignore[union-attr]

        gaps_resp = client.get(f"/graph/builds/{build_id}/gaps")
        assert gaps_resp.status_code == 200
        assert gaps_resp.json()["gaps"][0]["gap_id"] == "GAP:V-13:LCM-CF3018@A#CFG-008"

        # /graph/builds on reconciled COMPLETE build succeeds idempotently without rebuilding
        build_resp = client.post("/graph/builds", json={"manifest_id": manifest.manifest_id})
        assert build_resp.status_code == 200
        assert build_resp.json()["outcome"] == "ALREADY_COMPLETE"

        # Historical COMPLETE with missing Neo4j build returns 409 without mutating COMPLETE
        drv.mode = "missing"
        assert client.get(f"/graph/builds/{build_id}/gaps").status_code == 409
        assert client.post("/graph/builds", json={"manifest_id": manifest.manifest_id}).status_code == 409
        assert builds.get_build(build_id).state == "COMPLETE"  # type: ignore[union-attr]

        # Missing PG build returns 404 on /candidates and /gaps
        assert client.get("/graph/builds/MAN-0000000000000000/0.1.0/gaps").status_code == 404

        # POST /impact-runs reconciliation: active LOADING -> 409, outage -> 503 (releases claim),
        # PG LOADING + valid verified Neo4j COMPLETE -> repairs PG & succeeds 200
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "PROPOSED",
                    "actor_id": "USR-SYN-07",
                    "actor_role": "MANUFACTURING_ENGINEER",
                    "rationale": "Raise ECO",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/ecos/ECO-1042@A/transitions",
                json={
                    "to_state": "UNDER_IMPACT_ASSESSMENT",
                    "actor_id": "USR-SYN-03",
                    "actor_role": "LABELING_LEAD",
                    "rationale": "Assess ECO",
                },
            ).status_code
            == 200
        )
        imp_payload = {
            "eco_ref": "ECO-1042@A",
            "eco_content_hash": manifest.entry("ECO").sha256,
            "manifest_id": manifest.manifest_id,
        }
        # POST /impact-runs outage returns 503 while preserving COMPLETE and releasing Idempotency-Key claim
        drv.mode = "unavailable"
        assert (
            client.post("/impact-runs", json=imp_payload, headers={"Idempotency-Key": "imp-outage-1"}).status_code
            == 503
        )
        assert builds.get_build(build_id).state == "COMPLETE"  # type: ignore[union-attr]
        drv.mode = "valid"
        assert (
            client.post("/impact-runs", json=imp_payload, headers={"Idempotency-Key": "imp-outage-1"}).status_code
            == 200
        )

        # FAILED PG build is refused (409) even if Neo4j claims COMPLETE
        failed_id = f"{manifest.manifest_id}/0.1.0"
        # Use a separate manifest-compatible failed build id cleanly via another DB or new API test below
        # Here test incompatible loader_version build (0.0.9) is rejected with 409 on /candidates & /gaps
        old_id = f"{manifest.manifest_id}/0.0.9"
        builds.start_build(old_id, manifest.manifest_id, "0.0.9")
        builds.complete_build(old_id, checksum, 58, 137)
        drv.mode = "valid"
        assert client.get(f"/graph/builds/{old_id}/candidates", params={"eco_key": "ECO-1042"}).status_code == 409
        assert client.get(f"/graph/builds/{old_id}/gaps").status_code == 409
        assert builds.get_build(old_id).state == "COMPLETE"  # type: ignore[union-attr]

        # Corrupted Neo4j graph on COMPLETE build returns 409 while preserving PG COMPLETE
        class _RogueProxy:
            def __init__(self, inner: Any) -> None:
                self._inner = inner

            def execute_query(self, query: str, params: dict[str, Any] | None = None, **kwargs: Any) -> tuple:
                if "AS rogue_count" in query:
                    from tests.unit.test_impact_engine import _FakeRec

                    return [_FakeRec({"rogue_count": 1})], None, None
                return self._inner.execute_query(query, params, **kwargs)

        corrupt_client = TestClient(
            create_app(db_engine=engine, neo4j_driver=_RogueProxy(drv), data_root=DATA_ROOT)  # type: ignore[arg-type]
        )
        assert corrupt_client.get(f"/graph/builds/{build_id}/gaps").status_code == 409
        assert (
            corrupt_client.get(
                f"/graph/builds/{build_id}/candidates",
                params={"eco_key": "ECO-1042"},
            ).status_code
            == 409
        )
        assert builds.get_build(build_id).state == "COMPLETE"  # type: ignore[union-attr]

        # FAILED PG build on current version is refused with 409
        failed_id = f"{manifest.manifest_id}/0.1.0-failed"
        builds.start_build(failed_id, manifest.manifest_id, "0.1.0-failed")
        builds.fail_build(failed_id)
        assert client.get(f"/graph/builds/{failed_id}/gaps").status_code == 409
    finally:
        engine.dispose()


def test_api_lifespan_ownership_concurrency_rollback_drain_and_reinit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from threading import Barrier, Event, Thread

    import app.api.main as api_main
    from app.config import Settings

    # Forbid automatic init_schema() in lifespan or get_deps()
    def _forbid_init_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("init_schema() must never run during startup or get_deps()")

    monkeypatch.setattr(api_main, "init_schema", _forbid_init_schema, raising=False)

    db_file = tmp_path / "lifespan.db"
    pre_eng = create_db_engine(f"sqlite:///{db_file}")
    try:
        init_schema(pre_eng)
    finally:
        pre_eng.dispose()

    manifest, _ = frozen()
    model = project(baseline(), manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/0.1.0"

    class _TrackedEngine:
        def __init__(self, inner: Engine) -> None:
            self._inner = inner
            self.dispose_calls = 0

        def dispose(self) -> None:
            self.dispose_calls += 1
            self._inner.dispose()

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

    class _TrackedDriver(_FakeNeo4jDriver):
        def __init__(self) -> None:
            super().__init__(build_id, checksum, model)
            self.close_calls = 0
            self.verify_calls = 0

        def verify_connectivity(self) -> None:
            self.verify_calls += 1

        def close(self) -> None:
            self.close_calls += 1

    # 1. Externally injected resources are NOT closed on lifespan exit unless ownership transferred
    ext_eng = _TrackedEngine(create_db_engine(f"sqlite:///{db_file}"))
    ext_drv = _TrackedDriver()
    try:
        ext_app = api_main.create_app(
            db_engine=ext_eng,  # type: ignore[arg-type]
            neo4j_driver=ext_drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
        )
        with TestClient(ext_app) as ext_client:
            assert ext_client.get("/health").status_code == 200
            assert ext_client.get("/health/ready").status_code == 200
        assert ext_eng.dispose_calls == 0
        assert ext_drv.close_calls == 0
    finally:
        ext_eng._inner.dispose()

    # Ownership transfer closes externally supplied resources when requested
    xfer_eng = _TrackedEngine(create_db_engine(f"sqlite:///{db_file}"))
    xfer_drv = _TrackedDriver()
    xfer_app = api_main.create_app(
        db_engine=xfer_eng,  # type: ignore[arg-type]
        neo4j_driver=xfer_drv,  # type: ignore[arg-type]
        data_root=DATA_ROOT,
        owns_db_engine=True,
        owns_neo4j_driver=True,
    )
    with TestClient(xfer_app) as xfer_client:
        assert xfer_client.get("/health/ready").status_code == 200
    assert xfer_eng.dispose_calls == 1
    assert xfer_drv.close_calls == 1

    # 2. Partial startup failures roll back owned resources and allow clean retry
    created_engines: list[_TrackedEngine] = []
    created_drivers: list[_TrackedDriver] = []
    fail_pg_connect = False
    fail_neo4j_verify = False
    init_block_event: Event | None = None

    def _fake_create_engine(url: str, **_kw: Any) -> _TrackedEngine:
        eng = _TrackedEngine(create_db_engine(f"sqlite:///{db_file}"))
        if fail_pg_connect:
            orig_connect = eng._inner.connect

            def _bad_connect() -> Any:
                orig_connect().close()
                raise RuntimeError("pg secret://user:supersecret@host unavailable")

            eng.connect = _bad_connect  # type: ignore[method-assign]
        created_engines.append(eng)
        return eng

    class _FakeSettings:
        neo4j_database = "neo4j"
        data_root = DATA_ROOT

        @staticmethod
        def require_database_url() -> str:
            return f"sqlite:///{db_file}"

        @staticmethod
        def driver() -> _TrackedDriver:
            if init_block_event is not None:
                init_block_event.wait(timeout=5)
            drv = _TrackedDriver()
            if fail_neo4j_verify:
                def _bad_verify() -> None:
                    raise RuntimeError("neo4j auth neo4j/secretpassword failed")

                drv.verify_connectivity = _bad_verify  # type: ignore[method-assign]
            created_drivers.append(drv)
            return drv

    monkeypatch.setattr(api_main, "create_db_engine", _fake_create_engine)
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: _FakeSettings()))

    # 2a. PG connect failure disposes owned engine and returns 503 on /health/ready without secret leaks
    fail_pg_connect = True
    retry_app = api_main.create_app()
    assert len(created_engines) == 0
    retry_client = TestClient(retry_app)
    assert retry_client.get("/health").status_code == 200
    r_pg_fail = retry_client.get("/health/ready")
    assert r_pg_fail.status_code == 503
    assert "supersecret" not in r_pg_fail.text
    assert len(created_engines) == 1 and created_engines[0].dispose_calls == 1
    assert retry_app.state.lifecycle.state == "UNINIT"

    # 2b. Neo4j verify failure disposes BOTH owned driver and owned engine, then recovers on retry
    fail_pg_connect = False
    fail_neo4j_verify = True
    r_neo_fail = retry_client.get("/health/ready")
    assert r_neo_fail.status_code == 503
    assert "secretpassword" not in r_neo_fail.text
    assert len(created_engines) == 2 and created_engines[1].dispose_calls == 1
    assert len(created_drivers) == 1 and created_drivers[0].close_calls == 1
    assert retry_app.state.lifecycle.state == "UNINIT"

    # Retry succeeds once underlying failure clears
    fail_neo4j_verify = False
    r_ok = retry_client.get("/health/ready")
    assert r_ok.status_code == 200
    assert retry_app.state.lifecycle.state == "READY"
    created_drivers[-1].close()
    created_engines[-1].dispose()

    # 3. Single initialization under concurrent requests + concurrent get_deps() calls
    created_engines.clear()
    created_drivers.clear()
    conc_app = api_main.create_app()
    barrier = Barrier(8)
    deps_seen: list[Any] = []
    conc_errors: list[BaseException] = []

    def _call_get_deps() -> None:
        try:
            barrier.wait(timeout=5)
            deps_seen.append(conc_app.state.get_deps())
        except BaseException as exc:  # noqa: BLE001
            conc_errors.append(exc)

    threads = [Thread(target=_call_get_deps) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert not conc_errors
    assert len(created_engines) == 1
    assert len(created_drivers) == 1
    assert len({id(d) for d in deps_seen}) == 1
    assert created_drivers[0].verify_calls == 1
    created_drivers[0].close()
    created_engines[0].dispose()

    # 4. Lifespan does not block event loop during sync startup
    created_engines.clear()
    created_drivers.clear()
    init_block_event = Event()
    async_app = api_main.create_app()

    async def _run_nonblocking_check() -> int:
        ticks = 0

        async def _enter_lifespan() -> None:
            async with async_app.router.lifespan_context(async_app):
                pass

        task = asyncio.create_task(_enter_lifespan())
        await asyncio.sleep(0)
        ticks += 1
        assert init_block_event is not None
        init_block_event.set()
        await task
        return ticks

    assert asyncio.run(_run_nonblocking_check()) == 1
    assert len(created_engines) == 1 and created_engines[0].dispose_calls == 1
    assert len(created_drivers) == 1 and created_drivers[0].close_calls == 1
    init_block_event = None

    # 5. Active-request drain, CLOSING rejection, post-shutdown fail-closed, and explicit lifespan reinit
    created_engines.clear()
    created_drivers.clear()
    req_entered = Event()
    release_req = Event()
    drain_app = api_main.create_app(shutdown_grace_seconds=5.0)

    @drain_app.get("/_test/slow")
    def _slow_endpoint() -> dict[str, str]:
        _ = drain_app.state.get_deps()
        req_entered.set()
        assert release_req.wait(timeout=5)
        return {"done": "yes"}

    with TestClient(drain_app) as drain_client:
        slow_resp_holder: list[int] = []

        def _slow_call() -> None:
            slow_resp_holder.append(drain_client.get("/_test/slow").status_code)

        t_slow = Thread(target=_slow_call)
        t_slow.start()
        assert req_entered.wait(timeout=5)

        # Start shutdown in background while active request is mid-flight
        t_shut = Thread(target=drain_app.state.lifecycle.shutdown)
        t_shut.start()

        # Wait deterministically until coordinator enters CLOSING
        assert drain_app.state.lifecycle.wait_for_state("CLOSING", timeout=5.0)
        assert drain_client.get("/health").status_code == 200
        assert drain_client.get("/health/ready").status_code == 503
        assert drain_client.post("/source-docs/validate").status_code == 503
        # Shared Engine/Driver are NOT disposed while slow request is still active
        assert created_engines[0].dispose_calls == 0
        assert created_drivers[0].close_calls == 0

        release_req.set()
        t_slow.join(timeout=5)
        t_shut.join(timeout=5)
        assert slow_resp_holder == [200]
        assert created_engines[0].dispose_calls == 1
        assert created_drivers[0].close_calls == 1

    # After shutdown: CLOSED refuses requests & does NOT recreate engines/drivers
    assert drain_app.state.lifecycle.state == "CLOSED"
    assert len(created_engines) == 1 and len(created_drivers) == 1
    closed_client = TestClient(drain_app)
    assert closed_client.get("/health").status_code == 200
    assert closed_client.get("/health/ready").status_code == 503
    assert closed_client.post("/source-docs/validate").status_code == 503
    assert len(created_engines) == 1 and len(created_drivers) == 1

    # Explicit reinitialization via re-entering lifespan creates fresh owned resources cleanly
    with TestClient(drain_app) as reinit_client:
        assert drain_app.state.lifecycle.state == "READY"
        assert reinit_client.get("/health/ready").status_code == 200
    assert len(created_engines) == 2 and created_engines[1].dispose_calls == 1
    assert len(created_drivers) == 2 and created_drivers[1].close_calls == 1
    assert drain_app.state.lifecycle.state == "CLOSED"


def test_api_shutdown_grace_expiration_defers_disposal_and_exposes_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from threading import Event, Thread

    from sqlalchemy import text

    import app.api.main as api_main
    from app.config import Settings

    db_file = tmp_path / "grace_timeout.db"
    pre_eng = create_db_engine(f"sqlite:///{db_file}")
    try:
        init_schema(pre_eng)
    finally:
        pre_eng.dispose()

    manifest, _ = frozen()
    model = project(baseline(), manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/0.1.0"

    class _TrackedEngine:
        def __init__(self, inner: Engine) -> None:
            self._inner = inner
            self.dispose_calls = 0

        def dispose(self) -> None:
            self.dispose_calls += 1
            self._inner.dispose()

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

    class _TrackedDriver(_FakeNeo4jDriver):
        def __init__(self) -> None:
            super().__init__(build_id, checksum, model)
            self.close_calls = 0

        def verify_connectivity(self) -> None:
            if self.close_calls > 0:
                raise RuntimeError("driver already closed")

        def close(self) -> None:
            self.close_calls += 1

    created_engines: list[_TrackedEngine] = []
    created_drivers: list[_TrackedDriver] = []

    def _fake_create_engine(url: str, **_kw: Any) -> _TrackedEngine:
        eng = _TrackedEngine(create_db_engine(f"sqlite:///{db_file}"))
        created_engines.append(eng)
        return eng

    class _FakeSettings:
        neo4j_database = "neo4j"
        data_root = DATA_ROOT

        @staticmethod
        def require_database_url() -> str:
            return f"sqlite:///{db_file}"

        @staticmethod
        def driver() -> _TrackedDriver:
            drv = _TrackedDriver()
            created_drivers.append(drv)
            return drv

    monkeypatch.setattr(api_main, "create_db_engine", _fake_create_engine)
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: _FakeSettings()))

    # 1. Grace expiration with active request must NOT dispose owned resources mid-flight
    req_entered = Event()
    release_req = Event()
    slow_results: list[tuple[int, bool]] = []
    app = api_main.create_app(shutdown_grace_seconds=0.0)

    @app.get("/_test/slow_grace")
    def _slow_grace() -> dict[str, bool]:
        deps = app.state.get_deps()
        req_entered.set()
        assert release_req.wait(timeout=5)
        with deps.db_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        deps.neo4j_driver.verify_connectivity()
        return {"resources_alive": True}

    with TestClient(app) as client:
        def _run_slow() -> None:
            resp = client.get("/_test/slow_grace")
            slow_results.append((resp.status_code, resp.json().get("resources_alive", False)))

        t_slow = Thread(target=_run_slow)
        t_slow.start()
        try:
            assert req_entered.wait(timeout=5)

            with pytest.raises(api_main.AppShutdownTimeoutError):
                app.state.lifecycle.shutdown()

            # State remains CLOSING (not CLOSED), timeout is recorded, and owned resources are untouched
            assert app.state.lifecycle.state == "CLOSING"
            status = app.state.lifecycle.shutdown_status
            assert status.timed_out is True
            assert status.clean_drain is False
            assert status.active_requests_at_timeout == 1
            assert status.deferred_cleanup_pending is True
            assert created_engines[0].dispose_calls == 0
            assert created_drivers[0].close_calls == 0

            # Readiness exposes timeout safely while rejecting new work; liveness stays 200
            assert client.get("/health").status_code == 200
            ready = client.get("/health/ready")
            assert ready.status_code == 503
            assert ready.json()["ready"] is False
            assert ready.json()["shutdown_timed_out"] is True
            assert client.post("/source-docs/validate").status_code == 503
            with pytest.raises(api_main.AppShutdownError):
                app.state.lifecycle.startup()

            # Releasing the in-flight request completes using open resources, then triggers deferred cleanup
            release_req.set()
            t_slow.join(timeout=5)
            assert slow_results == [(200, True)]
            assert app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
            assert created_engines[0].dispose_calls == 1
            assert created_drivers[0].close_calls == 1

            after = app.state.lifecycle.shutdown_status
            assert after.timed_out is True
            assert after.clean_drain is False
            assert after.deferred_cleanup_pending is False
        finally:
            release_req.set()
            t_slow.join(timeout=5)

    # No duplicate disposal on lifespan exit once already CLOSED cleanly via deferred cleanup
    assert created_engines[0].dispose_calls == 1
    assert created_drivers[0].close_calls == 1

    # 2. Reinitializing resets prior shutdown timeout telemetry; lifespan itself surfaces timeout
    lifespan_app = api_main.create_app(shutdown_grace_seconds=0.0)

    async def _run_timed_out_lifespan() -> None:
        with pytest.raises(api_main.AppShutdownTimeoutError):
            async with lifespan_app.router.lifespan_context(lifespan_app):
                lifespan_app.state.lifecycle.begin_request()

    asyncio.run(_run_timed_out_lifespan())
    assert lifespan_app.state.lifecycle.state == "CLOSING"
    assert lifespan_app.state.lifecycle.shutdown_status.timed_out is True
    assert created_engines[1].dispose_calls == 0
    assert created_drivers[1].close_calls == 0

    lifespan_app.state.lifecycle.end_request()
    assert lifespan_app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert created_engines[1].dispose_calls == 1
    assert created_drivers[1].close_calls == 1

    with TestClient(lifespan_app) as fresh_client:
        assert lifespan_app.state.lifecycle.state == "READY"
        assert lifespan_app.state.lifecycle.shutdown_status.timed_out is False
        assert lifespan_app.state.lifecycle.shutdown_status.clean_drain is None
        assert fresh_client.get("/health/ready").status_code == 200
    assert lifespan_app.state.lifecycle.shutdown_status.clean_drain is True
    assert lifespan_app.state.lifecycle.shutdown_status.timed_out is False

    # 3. Multi-request timeout waits until the LAST active request finishes before disposing
    multi_app = api_main.create_app(shutdown_grace_seconds=0.0)
    multi_app.state.lifecycle.startup()
    multi_eng = created_engines[-1]
    multi_drv = created_drivers[-1]
    multi_app.state.lifecycle.begin_request()
    multi_app.state.lifecycle.begin_request()
    with pytest.raises(api_main.AppShutdownTimeoutError):
        multi_app.state.lifecycle.shutdown()
    assert multi_app.state.lifecycle.shutdown_status.active_requests_at_timeout == 2
    assert multi_eng.dispose_calls == 0
    assert multi_drv.close_calls == 0
    multi_app.state.lifecycle.end_request()
    # One request still active -> must remain CLOSING and keep resources open
    assert multi_app.state.lifecycle.state == "CLOSING"
    assert multi_eng.dispose_calls == 0
    assert multi_drv.close_calls == 0
    multi_app.state.lifecycle.end_request()
    assert multi_app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert multi_eng.dispose_calls == 1
    assert multi_drv.close_calls == 1

    # 4. Grace expiration during blocked initialization cleans up once init finishes under CLOSING
    init_entered = Event()
    release_init = Event()
    init_errors: list[BaseException] = []

    class _BlockedDriverSettings(_FakeSettings):
        @staticmethod
        def driver() -> _TrackedDriver:
            init_entered.set()
            assert release_init.wait(timeout=5)
            drv = _TrackedDriver()
            created_drivers.append(drv)
            return drv

    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: _BlockedDriverSettings()))
    init_timeout_app = api_main.create_app(shutdown_grace_seconds=0.0)

    def _run_blocked_get_deps() -> None:
        try:
            init_timeout_app.state.get_deps()
        except BaseException as exc:  # noqa: BLE001
            init_errors.append(exc)

    t_init = Thread(target=_run_blocked_get_deps)
    t_init.start()
    try:
        assert init_entered.wait(timeout=5)
        with pytest.raises(api_main.AppShutdownTimeoutError):
            init_timeout_app.state.lifecycle.shutdown()
        init_stat = init_timeout_app.state.lifecycle.shutdown_status
        assert init_stat.timed_out is True
        assert init_stat.clean_drain is False
        assert init_stat.initializing_at_timeout is True
        assert init_timeout_app.state.lifecycle.state == "CLOSING"
    finally:
        release_init.set()
        t_init.join(timeout=5)
    assert len(init_errors) == 1 and isinstance(init_errors[0], api_main.AppShutdownError)
    assert init_timeout_app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert created_engines[-1].dispose_calls == 1
    assert created_drivers[-1].close_calls == 1

    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: _FakeSettings()))

    # 5. External unowned resources are NOT closed even after deferred drain completes
    ext_eng = _TrackedEngine(create_db_engine(f"sqlite:///{db_file}"))
    ext_drv = _TrackedDriver()
    try:
        ext_app = api_main.create_app(
            db_engine=ext_eng,  # type: ignore[arg-type]
            neo4j_driver=ext_drv,  # type: ignore[arg-type]
            data_root=DATA_ROOT,
            shutdown_grace_seconds=0.0,
        )
        ext_app.state.lifecycle.startup()
        ext_app.state.lifecycle.begin_request()
        with pytest.raises(api_main.AppShutdownTimeoutError):
            ext_app.state.lifecycle.shutdown()
        assert ext_app.state.lifecycle.state == "CLOSING"
        assert ext_eng.dispose_calls == 0
        assert ext_drv.close_calls == 0
        ext_app.state.lifecycle.end_request()
        assert ext_app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
        assert ext_eng.dispose_calls == 0
        assert ext_drv.close_calls == 0
    finally:
        ext_eng._inner.dispose()


def _setup_lifecycle_harness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    db_name: str = "cycle1.db",
) -> dict[str, Any]:
    """Create a deterministic Engine/Driver/Settings test harness local to test_api.py."""
    from threading import Event

    import app.api.main as api_main
    from app.config import Settings

    db_file = tmp_path / db_name
    pre_eng = create_db_engine(f"sqlite:///{db_file}")
    try:
        init_schema(pre_eng)
    finally:
        pre_eng.dispose()

    manifest, _ = frozen()
    model = project(baseline(), manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = f"{manifest.manifest_id}/0.1.0"

    state: dict[str, Any] = {
        "api_main": api_main,
        "db_file": db_file,
        "created_engines": [],
        "created_drivers": [],
        "engine_dispose_exc": None,
        "engine_dispose_attr_exc": None,
        "driver_close_exc": None,
        "driver_close_attr_exc": None,
        "driver_close_gate": None,
        "driver_init_entered": None,
        "driver_init_release": None,
        "driver_init_excs": [],
        "driver_verify_excs": [],
        "close_started": None,
    }

    class _TrackedEngine:
        def __init__(self, inner: Engine) -> None:
            self._inner = inner
            self.dispose_calls = 0
            self.dispose_exc: BaseException | None = None
            self.dispose_attr_exc: BaseException | None = None

        def __getattribute__(self, name: str) -> Any:
            if name == "dispose":
                attr_exc = object.__getattribute__(self, "dispose_attr_exc")
                if attr_exc is not None:
                    raise attr_exc
            return object.__getattribute__(self, name)

        def dispose(self) -> None:
            self.dispose_calls += 1
            try:
                self._inner.dispose()
            finally:
                if self.dispose_exc is not None:
                    raise self.dispose_exc

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

    class _TrackedDriver(_FakeNeo4jDriver):
        def __init__(self) -> None:
            super().__init__(build_id, checksum, model)
            self.close_calls = 0
            self.close_exc: BaseException | None = None
            self.close_attr_exc: BaseException | None = None
            self.verify_exc: BaseException | None = None
            self.close_gate: Event | None = None
            self.close_started: Event | None = None

        def __getattribute__(self, name: str) -> Any:
            if name == "close":
                attr_exc = object.__getattribute__(self, "close_attr_exc")
                if attr_exc is not None:
                    raise attr_exc
            return object.__getattribute__(self, name)

        def verify_connectivity(self) -> None:
            if self.verify_exc is not None:
                raise self.verify_exc
            if self.close_calls > 0:
                raise RuntimeError("driver already closed")

        def close(self) -> None:
            self.close_calls += 1
            if self.close_started is not None:
                self.close_started.set()
            if self.close_gate is not None:
                assert self.close_gate.wait(timeout=5)
            if self.close_exc is not None:
                raise self.close_exc

    def _new_engine() -> _TrackedEngine:
        eng = _TrackedEngine(create_db_engine(f"sqlite:///{db_file}"))
        eng.dispose_exc = state["engine_dispose_exc"]
        eng.dispose_attr_exc = state["engine_dispose_attr_exc"]
        return eng

    def _new_driver() -> _TrackedDriver:
        drv = _TrackedDriver()
        drv.close_exc = state["driver_close_exc"]
        drv.close_attr_exc = state["driver_close_attr_exc"]
        drv.close_gate = state["driver_close_gate"]
        drv.close_started = state["close_started"]
        if state["driver_verify_excs"]:
            drv.verify_exc = state["driver_verify_excs"].pop(0)
        return drv

    def _fake_create_engine(url: str, **_kw: Any) -> _TrackedEngine:
        eng = _new_engine()
        state["created_engines"].append(eng)
        return eng

    class _FakeSettings:
        neo4j_database = "neo4j"
        data_root = DATA_ROOT

        @staticmethod
        def require_database_url() -> str:
            return f"sqlite:///{db_file}"

        @staticmethod
        def driver() -> _TrackedDriver:
            if state["driver_init_entered"] is not None:
                state["driver_init_entered"].set()
            if state["driver_init_release"] is not None:
                assert state["driver_init_release"].wait(timeout=5)
            if state["driver_init_excs"]:
                raise state["driver_init_excs"].pop(0)
            drv = _new_driver()
            state["created_drivers"].append(drv)
            return drv

    monkeypatch.setattr(api_main, "create_db_engine", _fake_create_engine)
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: _FakeSettings()))

    state["new_engine"] = _new_engine
    state["new_driver"] = _new_driver
    state["fake_settings"] = _FakeSettings
    return state


def test_api_owned_injected_resources_dispose_once_and_refuse_reinit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="owned_reinit.db")
    api_main = h["api_main"]
    owned_eng = h["new_engine"]()
    owned_drv = h["new_driver"]()
    try:
        owned_app = api_main.create_app(
            db_engine=owned_eng,
            neo4j_driver=owned_drv,
            data_root=DATA_ROOT,
            owns_db_engine=True,
            owns_neo4j_driver=True,
        )
        with TestClient(owned_app) as client:
            assert client.get("/health/ready").status_code == 200
        assert owned_eng.dispose_calls == 1
        assert owned_drv.close_calls == 1
        assert owned_app.state.lifecycle.state == "CLOSED"

        with pytest.raises(api_main.AppShutdownError):
            owned_app.state.lifecycle.startup()
        assert owned_eng.dispose_calls == 1
        assert owned_drv.close_calls == 1
    finally:
        owned_eng._inner.dispose()


def test_api_owned_injected_resources_shutdown_from_uninit_disposes_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="owned_uninit.db")
    api_main = h["api_main"]
    uninit_eng = h["new_engine"]()
    uninit_drv = h["new_driver"]()
    try:
        uninit_app = api_main.create_app(
            db_engine=uninit_eng,
            neo4j_driver=uninit_drv,
            data_root=DATA_ROOT,
            owns_db_engine=True,
            owns_neo4j_driver=True,
        )
        uninit_app.state.lifecycle.shutdown()
        assert uninit_app.state.lifecycle.state == "CLOSED"
        assert uninit_eng.dispose_calls == 1
        assert uninit_drv.close_calls == 1
        with pytest.raises(api_main.AppShutdownError):
            uninit_app.state.lifecycle.startup()
    finally:
        uninit_eng._inner.dispose()


def test_api_partial_owned_injection_disposes_both_on_shutdown_during_init(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="partial_owned.db")
    api_main = h["api_main"]
    partial_eng = h["new_engine"]()
    h["driver_init_entered"] = Event()
    h["driver_init_release"] = Event()
    init_errors: list[BaseException] = []
    try:
        partial_app = api_main.create_app(
            db_engine=partial_eng,
            data_root=DATA_ROOT,
            owns_db_engine=True,
            shutdown_grace_seconds=0.0,
        )

        def _run_partial_init() -> None:
            try:
                partial_app.state.get_deps()
            except BaseException as exc:  # noqa: BLE001
                init_errors.append(exc)

        t_partial = Thread(target=_run_partial_init)
        t_partial.start()
        try:
            assert h["driver_init_entered"].wait(timeout=5)
            with pytest.raises(api_main.AppShutdownTimeoutError):
                partial_app.state.lifecycle.shutdown()
            assert partial_eng.dispose_calls == 0
        finally:
            h["driver_init_release"].set()
            t_partial.join(timeout=5)
        assert len(init_errors) == 1 and isinstance(init_errors[0], api_main.AppShutdownError)
        assert partial_app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
        assert partial_eng.dispose_calls == 1
        assert h["created_drivers"][-1].close_calls == 1
    finally:
        partial_eng._inner.dispose()


def test_api_get_deps_init_base_exception_and_engine_dispose_base_exception_preserve_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    class _InitBaseException(BaseException):
        pass

    class _CleanupBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="base_eng_fail.db")
    h["engine_dispose_exc"] = _CleanupBaseException("dispose secret://pg@host failed")
    h["driver_init_excs"] = [_InitBaseException("fatal init interrupt")]
    app = h["api_main"].create_app()

    with caplog.at_level(logging.WARNING):
        with pytest.raises(_InitBaseException, match="fatal init interrupt"):
            app.state.get_deps()

    assert h["created_engines"][-1].dispose_calls == 1
    assert app.state.lifecycle.state == "UNINIT"
    assert any("_CleanupBaseException" in rec.message for rec in caplog.records)
    assert not any("secret://pg" in rec.message for rec in caplog.records)

    h["engine_dispose_exc"] = None
    assert app.state.get_deps() is not None
    assert app.state.lifecycle.state == "READY"
    app.state.lifecycle.shutdown()
    assert app.state.lifecycle.state == "CLOSED"


def test_api_get_deps_init_base_exception_and_driver_close_base_exception_preserve_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    class _InitBaseException(BaseException):
        pass

    class _DriverCleanupBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="base_drv_fail.db")
    h["driver_close_exc"] = _DriverCleanupBaseException("driver secret://neo4j@host close failed")
    h["driver_verify_excs"] = [_InitBaseException("verify_connectivity interrupted")]
    app = h["api_main"].create_app()

    with caplog.at_level(logging.WARNING):
        with pytest.raises(_InitBaseException, match="verify_connectivity interrupted"):
            app.state.get_deps()

    assert h["created_drivers"][-1].close_calls == 1
    assert h["created_engines"][-1].dispose_calls == 1
    assert app.state.lifecycle.state == "UNINIT"
    assert any("_DriverCleanupBaseException" in rec.message for rec in caplog.records)
    assert not any("secret://neo4j" in rec.message for rec in caplog.records)

    h["driver_close_exc"] = None
    assert app.state.get_deps() is not None
    app.state.lifecycle.shutdown()
    assert app.state.lifecycle.state == "CLOSED"


def test_api_get_deps_init_base_exception_when_both_cleanups_and_attr_lookup_fail_preserves_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    class _InitBaseException(BaseException):
        pass

    class _DriverAttrBaseException(BaseException):
        pass

    class _EngineCleanupBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="base_both_fail.db")
    h["driver_close_attr_exc"] = _DriverAttrBaseException("cannot access close")
    h["engine_dispose_exc"] = _EngineCleanupBaseException("dispose boom")
    h["driver_verify_excs"] = [_InitBaseException("original init failure")]
    app = h["api_main"].create_app()

    with caplog.at_level(logging.WARNING):
        with pytest.raises(_InitBaseException, match="original init failure"):
            app.state.get_deps()

    # Failure retrieving Driver.close must not prevent Engine.dispose() from running
    assert h["created_drivers"][-1].close_calls == 0
    assert h["created_engines"][-1].dispose_calls == 1
    assert app.state.lifecycle.state == "UNINIT"
    assert any("_DriverAttrBaseException" in rec.message for rec in caplog.records)
    assert any("_EngineCleanupBaseException" in rec.message for rec in caplog.records)

    h["driver_close_attr_exc"] = None
    h["engine_dispose_exc"] = None
    assert app.state.get_deps() is not None
    app.state.lifecycle.shutdown()
    assert app.state.lifecycle.state == "CLOSED"


def test_api_get_deps_base_exception_under_timed_out_closing_completes_deferred_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    class _BoomBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="base_closing.db")
    api_main = h["api_main"]
    h["driver_init_entered"] = Event()
    h["driver_init_release"] = Event()
    h["driver_init_excs"] = [_BoomBaseException("cancelled mid driver init")]
    closing_base_app = api_main.create_app(shutdown_grace_seconds=0.0)
    closing_errors: list[BaseException] = []

    def _run_closing_base() -> None:
        try:
            closing_base_app.state.get_deps()
        except BaseException as exc:  # noqa: BLE001
            closing_errors.append(exc)

    t_cb = Thread(target=_run_closing_base)
    t_cb.start()
    try:
        assert h["driver_init_entered"].wait(timeout=5)
        with pytest.raises(api_main.AppShutdownTimeoutError):
            closing_base_app.state.lifecycle.shutdown()
    finally:
        h["driver_init_release"].set()
        t_cb.join(timeout=5)
    assert len(closing_errors) == 1 and isinstance(closing_errors[0], _BoomBaseException)
    assert closing_base_app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert h["created_engines"][-1].dispose_calls == 1


def test_api_shutdown_wait_for_base_exception_resets_flag_and_allows_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _BoomBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="shut_wait_exc.db")
    app = h["api_main"].create_app(shutdown_grace_seconds=5.0)
    app.state.lifecycle.startup()
    coord = app.state.lifecycle
    orig_wait_for = coord._cond.wait_for

    def _boom_wait_for(*_args: Any, **_kwargs: Any) -> bool:
        raise _BoomBaseException("wait_for interrupted")

    monkeypatch.setattr(coord._cond, "wait_for", _boom_wait_for)
    with pytest.raises(_BoomBaseException, match="wait_for interrupted"):
        coord.shutdown()
    monkeypatch.setattr(coord._cond, "wait_for", orig_wait_for)
    coord.shutdown()
    assert coord.state == "CLOSED"


def test_api_normal_shutdown_cleanup_failures_attempt_both_and_reach_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    class _NormalCleanupBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="normal_cleanup_err.db")
    h["driver_close_exc"] = RuntimeError("driver close failed")
    h["engine_dispose_exc"] = RuntimeError("engine dispose failed: postgresql://secret:pw@host/db")
    err_app = h["api_main"].create_app()
    with caplog.at_level(logging.WARNING):
        err_app.state.lifecycle.startup()
        err_eng = h["created_engines"][-1]
        err_drv = h["created_drivers"][-1]
        err_app.state.lifecycle.shutdown()
    assert err_drv.close_calls == 1
    assert err_eng.dispose_calls == 1
    assert err_app.state.lifecycle.state == "CLOSED"
    assert any("driver" in rec.message.lower() for rec in caplog.records)
    assert any("engine" in rec.message.lower() for rec in caplog.records)
    assert not any("pw@host" in rec.message for rec in caplog.records)

    # Normal shutdown must NOT silently suppress BaseException, yet must still attempt engine and reach CLOSED
    h["driver_close_exc"] = _NormalCleanupBaseException("unrelated close base interrupt")
    h["engine_dispose_exc"] = None
    base_shut_app = h["api_main"].create_app()
    base_shut_app.state.lifecycle.startup()
    base_eng = h["created_engines"][-1]
    base_drv = h["created_drivers"][-1]
    with pytest.raises(_NormalCleanupBaseException, match="unrelated close base interrupt"):
        base_shut_app.state.lifecycle.shutdown()
    assert base_drv.close_calls == 1
    assert base_eng.dispose_calls == 1
    assert base_shut_app.state.lifecycle.state == "CLOSED"


def test_api_startup_waits_for_active_disposal_then_reinitializes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    from app.config import Settings

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="startup_wait_disp.db")
    close_started = Event()
    gate = Event()
    h["close_started"] = close_started
    h["driver_close_gate"] = gate

    disposing_app = h["api_main"].create_app()
    disposing_app.state.lifecycle.startup()
    t_shut = Thread(target=disposing_app.state.lifecycle.shutdown)
    t_shut.start()
    try:
        assert close_started.wait(timeout=5)
        h["close_started"] = None
        h["driver_close_gate"] = None
        monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: h["fake_settings"]()))

        reinit_waiting = Event()
        disp_coord = disposing_app.state.lifecycle
        orig_disp_wait_for = disp_coord._cond.wait_for

        def _signal_wait_for(predicate: Any, timeout: float | None = None) -> bool:
            reinit_waiting.set()
            return orig_disp_wait_for(predicate, timeout=timeout)

        monkeypatch.setattr(disp_coord._cond, "wait_for", _signal_wait_for)
        reinit_res: list[Any] = []
        reinit_errs: list[BaseException] = []

        def _reinit() -> None:
            try:
                reinit_res.append(disposing_app.state.lifecycle.startup())
            except BaseException as exc:  # noqa: BLE001
                reinit_errs.append(exc)

        t_reinit = Thread(target=_reinit)
        t_reinit.start()
        try:
            assert reinit_waiting.wait(timeout=5)
            gate.set()
            t_reinit.join(timeout=5)
            assert not reinit_errs
            assert len(reinit_res) == 1
            assert disposing_app.state.lifecycle.state == "READY"
        finally:
            monkeypatch.setattr(disp_coord._cond, "wait_for", orig_disp_wait_for)
            gate.set()
            t_reinit.join(timeout=5)
    finally:
        t_shut.join(timeout=5)
    disposing_app.state.lifecycle.shutdown()
    assert disposing_app.state.lifecycle.state == "CLOSED"


def test_api_unowned_injected_resources_allow_reinitialization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="unowned_reinit.db")
    unowned_eng = h["new_engine"]()
    unowned_drv = h["new_driver"]()
    try:
        unowned_app = h["api_main"].create_app(
            db_engine=unowned_eng,
            neo4j_driver=unowned_drv,
            data_root=DATA_ROOT,
        )
        with TestClient(unowned_app) as c1:
            assert c1.get("/health/ready").status_code == 200
        assert unowned_app.state.lifecycle.state == "CLOSED"
        with TestClient(unowned_app) as c2:
            assert c2.get("/health/ready").status_code == 200
        assert unowned_eng.dispose_calls == 0
        assert unowned_drv.close_calls == 0
    finally:
        unowned_eng._inner.dispose()


def test_api_end_request_underflow_logs_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="underflow.db")
    app = h["api_main"].create_app()
    with caplog.at_level(logging.ERROR):
        app.state.lifecycle.end_request()
    assert any("active_requests == 0" in rec.message for rec in caplog.records)


def test_api_get_deps_concurrent_waiter_wakes_and_recovers_after_base_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    class _InitBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="conc_waiter_init.db")
    h["driver_init_entered"] = Event()
    h["driver_init_release"] = Event()
    h["driver_init_excs"] = [_InitBaseException("primary init failed")]

    app = h["api_main"].create_app()
    coord = app.state.lifecycle
    waiter_waiting = Event()
    orig_cond_wait = coord._cond.wait

    def _signal_wait(timeout: float | None = None) -> bool:
        waiter_waiting.set()
        return orig_cond_wait(timeout=timeout)

    monkeypatch.setattr(coord._cond, "wait", _signal_wait)

    t1_errors: list[BaseException] = []
    t2_deps: list[Any] = []
    t2_errors: list[BaseException] = []

    def _primary_init() -> None:
        try:
            app.state.get_deps()
        except BaseException as exc:  # noqa: BLE001
            t1_errors.append(exc)

    def _waiting_caller() -> None:
        try:
            t2_deps.append(app.state.get_deps())
        except BaseException as exc:  # noqa: BLE001
            t2_errors.append(exc)

    t1 = Thread(target=_primary_init)
    t1.start()
    try:
        assert h["driver_init_entered"].wait(timeout=5)
        # Clear gate before second thread runs initialization after waking up
        h["driver_init_entered"] = None
        t2 = Thread(target=_waiting_caller)
        t2.start()
        try:
            assert waiter_waiting.wait(timeout=5)
            h["driver_init_release"].set()
            t1.join(timeout=5)
            t2.join(timeout=5)
            assert not t1.is_alive()
            assert not t2.is_alive()
        finally:
            h["driver_init_release"].set()
            t2.join(timeout=5)
    finally:
        monkeypatch.setattr(coord._cond, "wait", orig_cond_wait)
        t1.join(timeout=5)

    assert len(t1_errors) == 1 and isinstance(t1_errors[0], _InitBaseException)
    assert not t2_errors
    assert len(t2_deps) == 1
    assert coord.state == "READY"
    assert h["created_engines"][0].dispose_calls == 1
    coord.shutdown()
    assert coord.state == "CLOSED"
    assert h["created_engines"][1].dispose_calls == 1
    assert h["created_drivers"][0].close_calls == 1


def test_api_concurrent_shutdown_waiter_wakes_and_completes_when_primary_shutdown_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading
    from threading import Event, Thread

    class _ShutdownWaitBaseException(BaseException):
        pass

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="conc_waiter_shut.db")
    app = h["api_main"].create_app(shutdown_grace_seconds=5.0)
    coord = app.state.lifecycle
    coord.startup()
    eng = h["created_engines"][-1]
    drv = h["created_drivers"][-1]

    # Hold one active request so primary shutdown blocks in wait_for()
    coord.begin_request()
    t1_waiting = Event()
    t1_release = Event()
    t2_waiting = Event()
    orig_wait_for = coord._cond.wait_for

    t1_ref: list[Thread] = []
    t2_ref: list[Thread] = []

    def _guarded_wait_for(predicate: Any, timeout: float | None = None) -> bool:
        cur = threading.current_thread()
        if t1_ref and cur is t1_ref[0]:
            t1_waiting.set()
            assert orig_wait_for(lambda: t1_release.is_set(), timeout=5)
            raise _ShutdownWaitBaseException("primary shutdown wait interrupted")
        if t2_ref and cur is t2_ref[0] and not t2_waiting.is_set():
            t2_waiting.set()
        return orig_wait_for(predicate, timeout=timeout)

    monkeypatch.setattr(coord._cond, "wait_for", _guarded_wait_for)

    t1_errors: list[BaseException] = []
    t2_errors: list[BaseException] = []

    def _primary_shutdown() -> None:
        try:
            coord.shutdown()
        except BaseException as exc:  # noqa: BLE001
            t1_errors.append(exc)

    def _secondary_shutdown() -> None:
        try:
            coord.shutdown()
        except BaseException as exc:  # noqa: BLE001
            t2_errors.append(exc)

    t1 = Thread(target=_primary_shutdown)
    t2 = Thread(target=_secondary_shutdown)
    t1_ref.append(t1)
    t2_ref.append(t2)

    t1.start()
    try:
        assert t1_waiting.wait(timeout=5)
        t2.start()
        try:
            assert t2_waiting.wait(timeout=5)
            t1_release.set()
            with coord._cond:
                coord._cond.notify_all()
            t1.join(timeout=5)
            assert not t1.is_alive()
            assert len(t1_errors) == 1 and isinstance(t1_errors[0], _ShutdownWaitBaseException)

            # Release the active request so secondary shutdown waiter takes over and finishes cleanly
            coord.end_request()
            t2.join(timeout=5)
            assert not t2.is_alive()
            assert not t2_errors
        finally:
            t1_release.set()
            with coord._cond:
                coord._cond.notify_all()
            t2.join(timeout=5)
    finally:
        monkeypatch.setattr(coord._cond, "wait_for", orig_wait_for)
        t1.join(timeout=5)

    assert coord.state == "CLOSED"
    assert eng.dispose_calls == 1
    assert drv.close_calls == 1


def test_api_health_ready_after_app_shutdown_error_never_runs_untracked_probes_on_startup_race(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ready_race_closed.db")
    app = h["api_main"].create_app()
    coord = app.state.lifecycle
    coord.startup()
    coord.shutdown()
    assert coord.state == "CLOSED"

    orig_begin = coord.begin_request
    get_deps_calls = 0
    orig_get_deps = coord.get_deps

    def _counting_get_deps() -> Any:
        nonlocal get_deps_calls
        get_deps_calls += 1
        return orig_get_deps()

    def _racing_begin() -> None:
        try:
            orig_begin()
        except h["api_main"].AppShutdownError:
            # Simulate concurrent startup() transitioning CLOSED -> READY right after begin_request() fails
            coord.startup()
            raise

    monkeypatch.setattr(coord, "get_deps", _counting_get_deps)
    monkeypatch.setattr(coord, "begin_request", _racing_begin)

    client = TestClient(app)
    resp = client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "shutting_down", "ready": False}
    # health_ready() must NOT have called get_deps() untracked after AppShutdownError
    assert get_deps_calls == 0
    coord.shutdown()


def test_api_health_ready_preserves_shutdown_timed_out_when_get_deps_raises_app_shutdown_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ready_timeout_telemetry.db")
    api_main = h["api_main"]
    h["driver_init_entered"] = Event()
    h["driver_init_release"] = Event()

    app = api_main.create_app(shutdown_grace_seconds=0.0)
    client = TestClient(app)
    resp_holder: list[Any] = []

    def _call_ready() -> None:
        resp_holder.append(client.get("/health/ready"))

    t_ready = Thread(target=_call_ready)
    t_ready.start()
    try:
        assert h["driver_init_entered"].wait(timeout=5)
        with pytest.raises(api_main.AppShutdownTimeoutError):
            app.state.lifecycle.shutdown()
    finally:
        h["driver_init_release"].set()
        t_ready.join(timeout=5)

    assert len(resp_holder) == 1
    resp = resp_holder[0]
    assert resp.status_code == 503
    assert resp.json() == {"status": "shutting_down", "ready": False, "shutdown_timed_out": True}
    assert app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)


def test_api_health_ready_returns_503_shutting_down_if_closing_starts_during_probes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ready_mid_probe_closing.db")
    app = h["api_main"].create_app(shutdown_grace_seconds=5.0)
    app.state.lifecycle.startup()

    drv = h["created_drivers"][-1]
    probe_entered = Event()
    probe_release = Event()
    orig_verify = drv.verify_connectivity

    def _gated_verify() -> None:
        probe_entered.set()
        assert probe_release.wait(timeout=5)
        orig_verify()

    monkeypatch.setattr(drv, "verify_connectivity", _gated_verify)

    client = TestClient(app)
    resp_holder: list[Any] = []

    def _call_ready() -> None:
        resp_holder.append(client.get("/health/ready"))

    t_ready = Thread(target=_call_ready)
    t_ready.start()
    t_shut = Thread(target=app.state.lifecycle.shutdown)
    try:
        assert probe_entered.wait(timeout=5)
        t_shut.start()
        assert app.state.lifecycle.wait_for_state("CLOSING", timeout=5.0)
    finally:
        probe_release.set()
        t_ready.join(timeout=5)
        if t_shut.is_alive():
            t_shut.join(timeout=5)

    assert len(resp_holder) == 1
    resp = resp_holder[0]
    assert resp.status_code == 503
    assert resp.json() == {"status": "shutting_down", "ready": False}
    assert app.state.lifecycle.state == "CLOSED"


def test_api_health_ready_preserves_timed_out_when_startup_resets_closed_to_uninit_after_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ready_closed_uninit_race.db")
    api_main = h["api_main"]
    app = api_main.create_app(shutdown_grace_seconds=0.0)
    coord = app.state.lifecycle

    coord.startup()
    coord.begin_request()
    with pytest.raises(api_main.AppShutdownTimeoutError):
        coord.shutdown()
    coord.end_request()
    assert coord.wait_for_state("CLOSED", timeout=5.0)
    assert coord.shutdown_status.timed_out is True

    rejected_evt = Event()
    startup_done_evt = Event()
    orig_begin = coord.begin_request
    get_deps_calls = 0
    orig_get_deps = coord.get_deps

    def _counting_get_deps() -> Any:
        nonlocal get_deps_calls
        get_deps_calls += 1
        return orig_get_deps()

    def _raced_begin() -> None:
        try:
            orig_begin()
        except api_main.AppShutdownError:
            rejected_evt.set()
            assert startup_done_evt.wait(timeout=5)
            raise

    monkeypatch.setattr(coord, "get_deps", _counting_get_deps)
    monkeypatch.setattr(coord, "begin_request", _raced_begin)

    startup_errors: list[BaseException] = []

    def _run_startup() -> None:
        try:
            assert rejected_evt.wait(timeout=5)
            coord.startup()
        except BaseException as exc:  # noqa: BLE001
            startup_errors.append(exc)
        finally:
            startup_done_evt.set()

    t_startup = Thread(target=_run_startup)
    t_startup.start()
    try:
        client = TestClient(app)
        resp = client.get("/health/ready")
    finally:
        startup_done_evt.set()
        t_startup.join(timeout=5)

    assert not startup_errors
    assert coord.state == "READY"
    assert coord.shutdown_status.timed_out is False
    assert resp.status_code == 503
    assert resp.json() == {"status": "shutting_down", "ready": False, "shutdown_timed_out": True}
    assert get_deps_calls == 0
    coord.shutdown()


def test_api_lifespan_cancel_during_startup_waits_for_worker_and_cleans_up_without_race(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from threading import Event

    import anyio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_cancel_startup.db")
    h["driver_init_entered"] = Event()
    h["driver_init_release"] = Event()
    app = h["api_main"].create_app()

    async def _run() -> None:
        lifespan_scope: anyio.CancelScope | None = None
        scope_ready = anyio.Event()

        async def _enter_lifespan() -> None:
            nonlocal lifespan_scope
            with anyio.CancelScope() as scope:
                lifespan_scope = scope
                scope_ready.set()
                async with app.router.lifespan_context(app):
                    raise AssertionError("lifespan body must not be reached when cancelled during startup")

        with anyio.fail_after(10):
            async with anyio.create_task_group() as tg:
                tg.start_soon(_enter_lifespan)
                await scope_ready.wait()
                await anyio.to_thread.run_sync(h["driver_init_entered"].wait, 5.0)
                assert lifespan_scope is not None
                lifespan_scope.cancel()
                await anyio.sleep(0)
                assert h["created_engines"][0].dispose_calls == 0
                assert app.state.lifecycle.state == "UNINIT"
                h["driver_init_release"].set()
        assert lifespan_scope is not None and lifespan_scope.cancelled_caught is True

    try:
        asyncio.run(_run())
    finally:
        h["driver_init_release"].set()

    assert h["created_engines"][0].dispose_calls == 1
    assert h["created_drivers"][0].close_calls == 1
    assert app.state.lifecycle.state == "CLOSED"


def test_api_lifespan_raw_task_cancel_during_startup_does_not_race_with_running_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from threading import Event

    import anyio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_raw_cancel_startup.db")
    h["driver_init_entered"] = Event()
    h["driver_init_release"] = Event()
    app = h["api_main"].create_app()

    async def _run() -> None:
        async def _enter_lifespan() -> None:
            async with app.router.lifespan_context(app):
                raise AssertionError("lifespan body must not execute after raw task cancellation")

        task = asyncio.create_task(_enter_lifespan())
        try:
            await anyio.to_thread.run_sync(h["driver_init_entered"].wait, 5.0)
            task.cancel()
            await asyncio.sleep(0)
            # Shutdown must wait for in-progress startup worker rather than racing or disposing early
            assert h["created_engines"][0].dispose_calls == 0
            assert app.state.lifecycle.state == "UNINIT"
            h["driver_init_release"].set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=5.0)
        finally:
            h["driver_init_release"].set()
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    asyncio.run(_run())
    assert h["created_engines"][0].dispose_calls == 1
    assert h["created_drivers"][0].close_calls == 1
    assert app.state.lifecycle.state == "CLOSED"


def test_api_lifespan_startup_operational_error_preserves_exception_and_stays_uninit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_startup_err.db")
    h["driver_init_excs"] = [RuntimeError("neo4j unreachable at boot")]
    app = h["api_main"].create_app()

    async def _run() -> None:
        with pytest.raises(RuntimeError, match="neo4j unreachable at boot"):
            async with app.router.lifespan_context(app):
                raise AssertionError("lifespan body must not run on startup failure")

    asyncio.run(_run())
    assert h["created_engines"][0].dispose_calls == 1
    assert app.state.lifecycle.state == "UNINIT"

    # App remains retryable after operational startup failure
    with TestClient(app) as client:
        assert client.get("/health/ready").status_code == 200
    assert app.state.lifecycle.state == "CLOSED"


def test_api_lifespan_pre_cancelled_scope_on_exit_still_runs_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    import anyio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_precancel_exit.db")
    app = h["api_main"].create_app()

    async def _run() -> None:
        with anyio.fail_after(10):
            with anyio.CancelScope() as scope:
                async with app.router.lifespan_context(app):
                    assert app.state.lifecycle.state == "READY"
                    scope.cancel()
                    await anyio.lowlevel.checkpoint()
            assert scope.cancelled_caught is True

    asyncio.run(_run())
    assert h["created_engines"][0].dispose_calls == 1
    assert h["created_drivers"][0].close_calls == 1
    assert app.state.lifecycle.state == "CLOSED"


def test_api_lifespan_shutdown_timeout_during_exception_preserves_original_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_timeout_exc.db")
    app = h["api_main"].create_app(shutdown_grace_seconds=0.0)

    async def _run() -> None:
        with pytest.raises(RuntimeError, match="body failure"):
            async with app.router.lifespan_context(app):
                app.state.lifecycle.begin_request()
                raise RuntimeError("body failure")

    asyncio.run(_run())
    assert app.state.lifecycle.state == "CLOSING"
    assert app.state.lifecycle.shutdown_status.timed_out is True
    assert h["created_engines"][0].dispose_calls == 0
    assert h["created_drivers"][0].close_calls == 0

    app.state.lifecycle.end_request()
    assert app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert h["created_engines"][0].dispose_calls == 1
    assert h["created_drivers"][0].close_calls == 1


def test_api_lifespan_isolated_from_default_threadpool_starvation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from threading import Event, Lock

    import anyio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_limiter_iso.db")
    app = h["api_main"].create_app()

    async def _run() -> None:
        default_limiter = anyio.to_thread.current_default_thread_limiter()
        total = int(default_limiter.total_tokens)
        release_workers = Event()
        all_entered = anyio.Event()
        entered_lock = Lock()
        entered_count = 0
        token = anyio.lowlevel.current_token()

        def _occupy_default_worker() -> None:
            nonlocal entered_count
            with entered_lock:
                entered_count += 1
                is_last = entered_count == total
            if is_last:
                anyio.from_thread.run_sync(all_entered.set, token=token)
            assert release_workers.wait(timeout=10)

        with anyio.fail_after(10):
            async with anyio.create_task_group() as tg:
                try:
                    for _ in range(total):
                        tg.start_soon(anyio.to_thread.run_sync, _occupy_default_worker)

                    await all_entered.wait()
                    assert default_limiter.borrowed_tokens == total

                    # Lifespan startup and shutdown must succeed while all default-limiter tokens stay occupied
                    async with app.router.lifespan_context(app):
                        assert app.state.lifecycle.state == "READY"
                        assert default_limiter.borrowed_tokens == total
                    assert app.state.lifecycle.state == "CLOSED"
                    assert h["created_engines"][0].dispose_calls == 1
                    assert h["created_drivers"][0].close_calls == 1
                finally:
                    release_workers.set()

    asyncio.run(_run())


def test_api_lifecycle_limiter_runvar_isolated_across_sequential_event_loops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_runvar_loops.db")
    api_main = h["api_main"]
    app = api_main.create_app()
    seen_limiters: list[Any] = []

    async def _run_cycle() -> None:
        async with app.router.lifespan_context(app):
            assert app.state.lifecycle.state == "READY"
            lim = api_main._get_lifecycle_limiter()
            assert lim is api_main._get_lifecycle_limiter()
            seen_limiters.append(lim)
        assert app.state.lifecycle.state == "CLOSED"

    asyncio.run(_run_cycle())
    asyncio.run(_run_cycle())

    assert len(seen_limiters) == 2
    assert seen_limiters[0] is not seen_limiters[1]
    assert len(h["created_engines"]) == 2
    assert h["created_engines"][0].dispose_calls == 1
    assert h["created_engines"][1].dispose_calls == 1


def test_api_deferred_cleanup_does_not_block_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from threading import Event

    import anyio
    import httpx

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="deferred_nonblocking.db")
    close_started = Event()
    close_gate = Event()
    h["close_started"] = close_started
    h["driver_close_gate"] = close_gate

    api_main = h["api_main"]
    app = api_main.create_app(shutdown_grace_seconds=0.0)
    app.state.lifecycle.startup()

    req_entered = anyio.Event()
    release_req = anyio.Event()
    slow_status: list[int] = []

    @app.get("/_test/slow_async_deferred")
    async def _slow_async_deferred() -> dict[str, bool]:
        req_entered.set()
        await release_req.wait()
        return {"ok": True}

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async def _call_slow() -> None:
                resp = await client.get("/_test/slow_async_deferred")
                slow_status.append(resp.status_code)

            with anyio.fail_after(10):
                async with anyio.create_task_group() as tg:
                    try:
                        tg.start_soon(_call_slow)
                        await req_entered.wait()

                        with pytest.raises(api_main.AppShutdownTimeoutError):
                            app.state.lifecycle.shutdown()
                        assert app.state.lifecycle.state == "CLOSING"

                        release_req.set()
                        # Wait until drv.close() is actively running (and blocked on close_gate)
                        await anyio.to_thread.run_sync(close_started.wait, 5.0)
                        assert close_started.is_set()

                        # Event loop must stay responsive for /health while drv.close() is blocked
                        health_resp = await client.get("/health")
                        assert health_resp.status_code == 200
                        assert health_resp.json() == {"status": "ok"}
                        assert app.state.lifecycle.state == "CLOSING"
                    finally:
                        close_gate.set()

    try:
        asyncio.run(_run())
    finally:
        close_gate.set()

    assert slow_status == [200]
    assert h["created_drivers"][0].close_calls == 1
    assert h["created_engines"][0].dispose_calls == 1
    assert app.state.lifecycle.state == "CLOSED"


def test_api_deferred_cleanup_dispatch_failure_and_cancellation_no_double_disposal_and_preserve_exc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from threading import Event

    import anyio
    import httpx

    # 1. Worker-dispatch failure before worker starts falls back cleanly without stuck flags
    h1 = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="deferred_dispatch_fail.db")
    api_main = h1["api_main"]
    app1 = api_main.create_app(shutdown_grace_seconds=0.0)
    app1.state.lifecycle.startup()

    req_entered1 = anyio.Event()
    release_req1 = anyio.Event()

    @app1.get("/_test/slow_dispatch_fail")
    async def _slow_dispatch_fail() -> dict[str, bool]:
        req_entered1.set()
        await release_req1.wait()
        return {"ok": True}

    orig_run_sync = anyio.to_thread.run_sync

    async def _fail_before_worker(func: Any, *args: Any, **kwargs: Any) -> Any:
        if getattr(func, "__name__", "") == "_finish":
            raise RuntimeError("worker dispatch failed")
        return await orig_run_sync(func, *args, **kwargs)

    async def _run_dispatch_fail() -> int:
        transport = httpx.ASGITransport(app=app1)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            statuses: list[int] = []

            async def _call() -> None:
                statuses.append((await client.get("/_test/slow_dispatch_fail")).status_code)

            async with anyio.create_task_group() as tg:
                tg.start_soon(_call)
                await req_entered1.wait()
                with pytest.raises(api_main.AppShutdownTimeoutError):
                    app1.state.lifecycle.shutdown()
                monkeypatch.setattr(anyio.to_thread, "run_sync", _fail_before_worker)
                release_req1.set()
            return statuses[0]

    try:
        assert asyncio.run(_run_dispatch_fail()) == 200
    finally:
        monkeypatch.setattr(anyio.to_thread, "run_sync", orig_run_sync)

    assert h1["created_drivers"][0].close_calls == 1
    assert h1["created_engines"][0].dispose_calls == 1
    assert app1.state.lifecycle.state == "CLOSED"
    assert app1.state.lifecycle._disposing is False

    # 2. Cancellation after worker started does NOT double-dispose and completes cleanly
    h2 = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="deferred_post_start_cancel.db")
    close_started2 = Event()
    close_gate2 = Event()
    h2["close_started"] = close_started2
    h2["driver_close_gate"] = close_gate2
    app2 = api_main.create_app(shutdown_grace_seconds=0.0)
    app2.state.lifecycle.startup()

    req_entered2 = anyio.Event()
    release_req2 = anyio.Event()

    @app2.get("/_test/slow_post_cancel")
    async def _slow_post_cancel() -> dict[str, bool]:
        req_entered2.set()
        await release_req2.wait()
        return {"ok": True}

    async def _cancel_after_start(func: Any, *args: Any, **kwargs: Any) -> Any:
        if getattr(func, "__name__", "") == "_finish":
            # Start worker normally, wait until worker entered _finish, then simulate raw cancel on await
            t_worker_done = Event()

            def _wrapped() -> Any:
                try:
                    return func(*args)
                finally:
                    t_worker_done.set()

            import threading

            threading.Thread(target=_wrapped, daemon=True).start()
            await orig_run_sync(close_started2.wait, 5.0)
            raise asyncio.CancelledError("await cancelled after worker started")
        return await orig_run_sync(func, *args, **kwargs)

    async def _run_post_cancel() -> list[BaseException]:
        call_errors: list[BaseException] = []
        transport = httpx.ASGITransport(app=app2)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async def _call() -> None:
                try:
                    await client.get("/_test/slow_post_cancel")
                except BaseException as exc:  # noqa: BLE001
                    call_errors.append(exc)
                    raise

            async with anyio.create_task_group() as tg:
                tg.start_soon(_call)
                await req_entered2.wait()
                with pytest.raises(api_main.AppShutdownTimeoutError):
                    app2.state.lifecycle.shutdown()
                monkeypatch.setattr(anyio.to_thread, "run_sync", _cancel_after_start)
                release_req2.set()
        return call_errors

    try:
        post_errors = asyncio.run(_run_post_cancel())
    finally:
        monkeypatch.setattr(anyio.to_thread, "run_sync", orig_run_sync)
        close_gate2.set()

    assert len(post_errors) == 1 and isinstance(post_errors[0], asyncio.CancelledError)
    assert app2.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert h2["created_drivers"][0].close_calls == 1
    assert h2["created_engines"][0].dispose_calls == 1

    # 3. Endpoint exception is preserved when deferred cleanup also fails
    class _EndpointBoom(RuntimeError):
        pass

    class _CleanupBoom(BaseException):
        pass

    h3 = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="deferred_preserve_exc.db")
    h3["driver_close_exc"] = _CleanupBoom("cleanup failed")
    app3 = api_main.create_app(shutdown_grace_seconds=0.0)
    app3.state.lifecycle.startup()

    req_entered3 = anyio.Event()
    release_req3 = anyio.Event()

    @app3.get("/_test/endpoint_and_cleanup_fail")
    async def _endpoint_and_cleanup_fail() -> dict[str, bool]:
        req_entered3.set()
        await release_req3.wait()
        raise _EndpointBoom("endpoint boom")

    async def _run_preserve() -> None:
        transport = httpx.ASGITransport(app=app3, raise_app_exceptions=True)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async def _call() -> None:
                await client.get("/_test/endpoint_and_cleanup_fail")

            with pytest.raises(BaseExceptionGroup) as exc_group:
                async with anyio.create_task_group() as tg:
                    tg.start_soon(_call)
                    await req_entered3.wait()
                    with pytest.raises(api_main.AppShutdownTimeoutError):
                        app3.state.lifecycle.shutdown()
                    release_req3.set()
            assert any(isinstance(e, _EndpointBoom) for e in exc_group.value.exceptions)

    asyncio.run(_run_preserve())
    assert h3["created_drivers"][0].close_calls == 1
    assert h3["created_engines"][0].dispose_calls == 1
    assert app3.state.lifecycle.state == "CLOSED"


def test_api_streaming_response_keeps_resources_alive_until_stream_completes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from collections.abc import AsyncIterator

    import anyio
    from starlette.responses import StreamingResponse

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="stream_drain.db")
    api_main = h["api_main"]
    app = api_main.create_app(shutdown_grace_seconds=0.0)
    app.state.lifecycle.startup()

    release_chunk2 = anyio.Event()

    @app.get("/_test/stream")
    async def _stream_route() -> StreamingResponse:
        deps = app.state.get_deps()

        async def _gen() -> AsyncIterator[bytes]:
            yield b"part1:"
            await release_chunk2.wait()
            deps.neo4j_driver.verify_connectivity()
            yield b"part2"

        return StreamingResponse(_gen(), media_type="text/plain")

    async def _run() -> bytes:
        chunk1_sent = anyio.Event()
        collected = bytearray()

        async def _receive() -> dict[str, Any]:
            await release_chunk2.wait()
            return {"type": "http.disconnect"}

        async def _send(msg: dict[str, Any]) -> None:
            if msg["type"] == "http.response.body":
                body = msg.get("body", b"")
                if body:
                    collected.extend(body)
                if body == b"part1:":
                    chunk1_sent.set()

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/_test/stream",
            "raw_path": b"/_test/stream",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }
        with anyio.fail_after(10):
            async with anyio.create_task_group() as tg:
                try:
                    tg.start_soon(app, scope, _receive, _send)
                    await chunk1_sent.wait()

                    with pytest.raises(api_main.AppShutdownTimeoutError):
                        app.state.lifecycle.shutdown()
                    assert app.state.lifecycle.state == "CLOSING"
                    assert h["created_drivers"][0].close_calls == 0
                    assert h["created_engines"][0].dispose_calls == 0
                finally:
                    release_chunk2.set()
        return bytes(collected)

    body = asyncio.run(_run())
    assert body == b"part1:part2"
    assert app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert h["created_drivers"][0].close_calls == 1
    assert h["created_engines"][0].dispose_calls == 1


def test_api_background_task_keeps_resources_alive_until_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    import anyio
    import httpx
    from starlette.background import BackgroundTask
    from starlette.responses import JSONResponse

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="bg_task_drain.db")
    api_main = h["api_main"]
    app = api_main.create_app(shutdown_grace_seconds=0.0)
    app.state.lifecycle.startup()

    bg_entered = anyio.Event()
    release_bg = anyio.Event()
    bg_finished = anyio.Event()

    @app.get("/_test/bg")
    async def _bg_route() -> JSONResponse:
        deps = app.state.get_deps()

        async def _bg_work() -> None:
            bg_entered.set()
            await release_bg.wait()
            deps.neo4j_driver.verify_connectivity()
            bg_finished.set()

        return JSONResponse({"queued": True}, background=BackgroundTask(_bg_work))

    async def _run() -> int:
        transport = httpx.ASGITransport(app=app)
        with anyio.fail_after(10):
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                statuses: list[int] = []

                async def _call() -> None:
                    statuses.append((await client.get("/_test/bg")).status_code)

                async with anyio.create_task_group() as tg:
                    try:
                        tg.start_soon(_call)
                        await bg_entered.wait()

                        with pytest.raises(api_main.AppShutdownTimeoutError):
                            app.state.lifecycle.shutdown()
                        assert app.state.lifecycle.state == "CLOSING"
                        assert h["created_drivers"][0].close_calls == 0
                        assert h["created_engines"][0].dispose_calls == 0
                    finally:
                        release_bg.set()
                return statuses[0]

    assert asyncio.run(_run()) == 200
    assert bg_finished.is_set()
    assert app.state.lifecycle.wait_for_state("CLOSED", timeout=5.0)
    assert h["created_drivers"][0].close_calls == 1
    assert h["created_engines"][0].dispose_calls == 1


def test_api_active_websocket_delays_shutdown_until_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ws_active_drain.db")
    app = h["api_main"].create_app(shutdown_grace_seconds=5.0)
    ws_accepted = Event()

    @app.websocket("/_test/ws")
    async def _ws_endpoint(websocket: WebSocket) -> None:
        deps = app.state.get_deps()
        await websocket.accept()
        deps.neo4j_driver.verify_connectivity()
        ws_accepted.set()
        msg = await websocket.receive_text()
        deps.neo4j_driver.verify_connectivity()
        await websocket.send_text(f"ack:{msg}")
        await websocket.close()

    with TestClient(app) as client:
        with client.websocket_connect("/_test/ws") as ws:
            assert ws_accepted.wait(timeout=5)
            t_shut = Thread(target=app.state.lifecycle.shutdown)
            t_shut.start()
            try:
                assert app.state.lifecycle.wait_for_state("CLOSING", timeout=5.0)
                assert h["created_drivers"][0].close_calls == 0
                assert h["created_engines"][0].dispose_calls == 0

                ws.send_text("hello")
                assert ws.receive_text() == "ack:hello"
            finally:
                if t_shut.is_alive():
                    pass
        t_shut.join(timeout=5)
        assert not t_shut.is_alive()

    assert app.state.lifecycle.state == "CLOSED"
    assert h["created_drivers"][0].close_calls == 1
    assert h["created_engines"][0].dispose_calls == 1


def test_api_websocket_rejected_during_closing_and_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from starlette.websockets import WebSocketDisconnect

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ws_reject.db")
    api_main = h["api_main"]
    app = api_main.create_app(shutdown_grace_seconds=0.0)

    @app.websocket("/_test/ws_reject")
    async def _ws_reject(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.close()

    coord = app.state.lifecycle
    coord.startup()
    coord.begin_request()
    with pytest.raises(api_main.AppShutdownTimeoutError):
        coord.shutdown()
    assert coord.state == "CLOSING"

    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect) as exc_closing:
        with client.websocket_connect("/_test/ws_reject"):
            pass
    assert exc_closing.value.code == 1013
    assert coord.state == "CLOSING"

    coord.end_request()
    assert coord.wait_for_state("CLOSED", timeout=5.0)

    with pytest.raises(WebSocketDisconnect) as exc_closed:
        with client.websocket_connect("/_test/ws_reject"):
            pass
    assert exc_closed.value.code == 1013
    assert coord.state == "CLOSED"


def test_api_http_request_accounting_released_exactly_once_including_exceptions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="http_accounting.db")
    api_main = h["api_main"]
    app = api_main.create_app()

    @app.get("/_test/raise_shutdown")
    def _raise_shutdown() -> None:
        raise api_main.AppShutdownError("mid-handler shutdown")

    @app.get("/_test/raise_runtime")
    def _raise_runtime() -> None:
        raise RuntimeError("unhandled boom")

    coord = app.state.lifecycle
    begin_calls = 0
    release_calls = 0
    orig_begin = coord.begin_request
    orig_release = coord.release_request

    def _count_begin() -> None:
        nonlocal begin_calls
        begin_calls += 1
        orig_begin()

    def _count_release() -> Any:
        nonlocal release_calls
        release_calls += 1
        return orig_release()

    monkeypatch.setattr(coord, "begin_request", _count_begin)
    monkeypatch.setattr(coord, "release_request", _count_release)

    with caplog.at_level(logging.ERROR):
        with TestClient(app, raise_server_exceptions=False) as client:
            assert client.get("/health").status_code == 200
            assert (begin_calls, release_calls) == (0, 0)

            assert client.get("/health/ready").status_code == 200
            assert (begin_calls, release_calls) == (1, 1)

            assert client.get("/does-not-exist").status_code == 404
            assert (begin_calls, release_calls) == (2, 2)

            assert client.get("/_test/raise_shutdown").status_code == 503
            assert (begin_calls, release_calls) == (3, 3)

            assert client.get("/_test/raise_runtime").status_code == 500
            assert (begin_calls, release_calls) == (4, 4)

        # Rejected request in CLOSED attempts begin_request() once and never calls release_request()
        assert client.post("/source-docs/validate").status_code == 503
        assert (begin_calls, release_calls) == (5, 4)
        assert client.get("/health").status_code == 200
        assert (begin_calls, release_calls) == (5, 4)

    assert not any("active_requests == 0" in rec.message for rec in caplog.records)


def test_api_non_http_custom_asgi_scope_passed_through_without_accounting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="custom_asgi_scope.db")
    app = h["api_main"].create_app()
    coord = app.state.lifecycle

    seen_scopes: list[str] = []
    orig_router = app.router

    async def _router_with_custom(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "custom.telemetry":
            seen_scopes.append(scope["type"])
            await send({"type": "custom.ack", "ok": True})
            return
        await orig_router(scope, receive, send)

    app.router = _router_with_custom  # type: ignore[assignment]

    begin_calls = 0
    release_calls = 0
    orig_begin = coord.begin_request
    orig_release = coord.release_request

    def _count_begin() -> None:
        nonlocal begin_calls
        begin_calls += 1
        orig_begin()

    def _count_release() -> Any:
        nonlocal release_calls
        release_calls += 1
        return orig_release()

    monkeypatch.setattr(coord, "begin_request", _count_begin)
    monkeypatch.setattr(coord, "release_request", _count_release)

    sent: list[dict[str, Any]] = []

    async def _receive() -> dict[str, Any]:
        return {"type": "custom.msg"}

    async def _send(msg: dict[str, Any]) -> None:
        sent.append(msg)

    async def _call_custom() -> None:
        await app({"type": "custom.telemetry", "path": "/telemetry"}, _receive, _send)

    coord.startup()
    asyncio.run(_call_custom())
    coord.shutdown()
    assert coord.state == "CLOSED"
    asyncio.run(_call_custom())

    assert seen_scopes == ["custom.telemetry", "custom.telemetry"]
    assert len(sent) == 2
    assert (begin_calls, release_calls) == (0, 0)


def test_api_lifespan_raw_cancel_and_dispatch_failure_on_shutdown_runs_once_and_preserves_exc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    import anyio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="lifespan_shutdown_fallback.db")
    api_main = h["api_main"]

    # 1. Raw Task.cancel() while waiting on _get_lifecycle_limiter() in lifespan finally:
    app1 = api_main.create_app()

    async def _run_raw_cancel_on_shutdown() -> None:
        entered = asyncio.Event()
        exit_body = asyncio.Event()

        async def _life() -> None:
            async with app1.router.lifespan_context(app1):
                entered.set()
                await exit_body.wait()

        task = asyncio.create_task(_life())
        borrowers = [object() for _ in range(4)]
        lim = api_main._get_lifecycle_limiter()
        acquired: list[object] = []
        try:
            await entered.wait()
            for b in borrowers:
                await lim.acquire_on_behalf_of(b)
                acquired.append(b)
            exit_body.set()
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=5.0)
        finally:
            for b in acquired:
                lim.release_on_behalf_of(b)

    asyncio.run(_run_raw_cancel_on_shutdown())
    assert app1.state.lifecycle.state == "CLOSED"
    assert h["created_engines"][0].dispose_calls == 1
    assert h["created_drivers"][0].close_calls == 1

    # 2. Worker-dispatch failure before _run_shutdown_once runs still executes shutdown once
    app2 = api_main.create_app()
    orig_run_sync = anyio.to_thread.run_sync

    async def _fail_shutdown_dispatch(func: Any, *args: Any, **kwargs: Any) -> Any:
        if getattr(func, "__name__", "") == "_run_shutdown_once":
            raise RuntimeError("lifecycle worker dispatch failed")
        return await orig_run_sync(func, *args, **kwargs)

    async def _run_dispatch_failure() -> None:
        async with app2.router.lifespan_context(app2):
            assert app2.state.lifecycle.state == "READY"
            monkeypatch.setattr(anyio.to_thread, "run_sync", _fail_shutdown_dispatch)

    try:
        asyncio.run(_run_dispatch_failure())
    finally:
        monkeypatch.setattr(anyio.to_thread, "run_sync", orig_run_sync)

    assert app2.state.lifecycle.state == "CLOSED"
    assert h["created_engines"][1].dispose_calls == 1
    assert h["created_drivers"][1].close_calls == 1

    # 3. Active exception in lifespan body is preserved when raw cancel hits teardown
    app3 = api_main.create_app()

    class _BodyBoom(RuntimeError):
        pass

    async def _run_body_exc_and_raw_cancel() -> None:
        borrowers = [object() for _ in range(4)]
        lim = api_main._get_lifecycle_limiter()
        acquired: list[object] = []
        in_body = asyncio.Event()

        async def _life() -> None:
            async with app3.router.lifespan_context(app3):
                for b in borrowers:
                    await lim.acquire_on_behalf_of(b)
                    acquired.append(b)
                in_body.set()
                raise _BodyBoom("lifespan body failed")

        task = asyncio.create_task(_life())
        try:
            await in_body.wait()
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(_BodyBoom, match="lifespan body failed"):
                await asyncio.wait_for(task, timeout=5.0)
        finally:
            for b in acquired:
                lim.release_on_behalf_of(b)

    asyncio.run(_run_body_exc_and_raw_cancel())
    assert app3.state.lifecycle.state == "CLOSED"
    assert h["created_engines"][2].dispose_calls == 1
    assert h["created_drivers"][2].close_calls == 1


def test_api_deferred_cleanup_pre_entry_race_runs_exactly_once_and_preserves_exc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import asyncio
    import logging
    import threading
    from threading import Event

    import anyio

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="deferred_pre_entry_race.db")
    api_main = h["api_main"]

    # Subcase A: Worker is scheduled, awaits pre-entry gate before entering _finish,
    # raw task cancel fires first (fallback claims), then worker proceeds into _finish -> NO double close!
    app1 = api_main.create_app(shutdown_grace_seconds=0.0)
    app1.state.lifecycle.startup()
    orig_run_sync = anyio.to_thread.run_sync

    worker_scheduled = Event()
    release_worker_entry = Event()
    worker_done = Event()

    async def _pre_entry_race_run_sync(func: Any, *args: Any, **kwargs: Any) -> Any:
        if getattr(func, "__name__", "") == "_finish":
            def _raced_worker() -> None:
                try:
                    worker_scheduled.set()
                    assert release_worker_entry.wait(timeout=5.0)
                    func(*args)
                finally:
                    worker_done.set()

            threading.Thread(target=_raced_worker, daemon=True).start()
            await asyncio.Future()  # cancelled cleanly by raw task.cancel()
        return await orig_run_sync(func, *args, **kwargs)

    monkeypatch.setattr(anyio.to_thread, "run_sync", _pre_entry_race_run_sync)

    async def _run_race_a() -> None:
        app1.state.lifecycle.begin_request()
        with pytest.raises(api_main.AppShutdownTimeoutError):
            app1.state.lifecycle.shutdown()

        task = asyncio.create_task(api_main._release_and_finalize(app1.state.lifecycle, active_exc=None))
        await orig_run_sync(worker_scheduled.wait, 5.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=5.0)
        release_worker_entry.set()
        await orig_run_sync(worker_done.wait, 5.0)

    try:
        with caplog.at_level(logging.ERROR):
            asyncio.run(_run_race_a())
    finally:
        release_worker_entry.set()
        monkeypatch.setattr(anyio.to_thread, "run_sync", orig_run_sync)

    assert h["created_drivers"][0].close_calls == 1
    assert h["created_engines"][0].dispose_calls == 1
    assert app1.state.lifecycle.state == "CLOSED"
    assert app1.state.lifecycle._disposing is False
    assert not any("active_requests == 0" in rec.message for rec in caplog.records)

    # Subcase B: Same pre-entry race while endpoint exception is active preserves original active_exc
    class _EndpointBoom(RuntimeError):
        pass

    app2 = api_main.create_app(shutdown_grace_seconds=0.0)
    app2.state.lifecycle.startup()
    worker_scheduled2 = Event()
    release_worker_entry2 = Event()
    worker_done2 = Event()

    async def _pre_entry_race_run_sync2(func: Any, *args: Any, **kwargs: Any) -> Any:
        if getattr(func, "__name__", "") == "_finish":
            def _raced_worker2() -> None:
                try:
                    worker_scheduled2.set()
                    assert release_worker_entry2.wait(timeout=5.0)
                    func(*args)
                finally:
                    worker_done2.set()

            threading.Thread(target=_raced_worker2, daemon=True).start()
            await asyncio.Future()
        return await orig_run_sync(func, *args, **kwargs)

    @app2.get("/_test/race_boom")
    async def _race_boom() -> None:
        raise _EndpointBoom("active endpoint boom")

    monkeypatch.setattr(anyio.to_thread, "run_sync", _pre_entry_race_run_sync2)

    async def _run_race_b() -> None:
        import httpx

        app2.state.lifecycle.begin_request()
        with pytest.raises(api_main.AppShutdownTimeoutError):
            app2.state.lifecycle.shutdown()

        # Re-open accounting cleanly via direct finalize after endpoint error
        app2.state.lifecycle._active_requests = 0
        # Test via ASGI middleware using a direct request that starts before shutdown
        # Reset cleanly with active_exc passed through _release_and_finalize:
        app2.state.lifecycle._state = "READY"
        app2.state.lifecycle.begin_request()
        with pytest.raises(api_main.AppShutdownTimeoutError):
            app2.state.lifecycle.shutdown()

        async def _call_finalize_with_exc() -> None:
            try:
                raise _EndpointBoom("active endpoint boom")
            except _EndpointBoom as exc:
                await api_main._release_and_finalize(app2.state.lifecycle, active_exc=exc)
                raise

        _ = httpx.ASGITransport(app=app2)
        task = asyncio.create_task(_call_finalize_with_exc())
        await orig_run_sync(worker_scheduled2.wait, 5.0)
        task.cancel()
        with pytest.raises(_EndpointBoom, match="active endpoint boom"):
            await asyncio.wait_for(task, timeout=5.0)
        release_worker_entry2.set()
        await orig_run_sync(worker_done2.wait, 5.0)

    try:
        asyncio.run(_run_race_b())
    finally:
        release_worker_entry2.set()
        monkeypatch.setattr(anyio.to_thread, "run_sync", orig_run_sync)

    assert h["created_drivers"][1].close_calls == 1
    assert h["created_engines"][1].dispose_calls == 1
    assert app2.state.lifecycle.state == "CLOSED"


def test_api_shutdown_with_positive_grace_waits_for_concurrent_init_cleanup_before_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="positive_grace_init_close.db")
    api_main = h["api_main"]
    close_started = Event()
    close_gate = Event()
    h["driver_init_entered"] = Event()
    h["driver_init_release"] = Event()
    h["close_started"] = close_started
    h["driver_close_gate"] = close_gate

    app = api_main.create_app(shutdown_grace_seconds=5.0)
    coord = app.state.lifecycle
    init_errors: list[BaseException] = []
    shut_errors: list[BaseException] = []
    reinit_errors: list[BaseException] = []

    def _run_init() -> None:
        try:
            app.state.get_deps()
        except BaseException as exc:  # noqa: BLE001
            init_errors.append(exc)

    def _run_shutdown() -> None:
        try:
            coord.shutdown()
        except BaseException as exc:  # noqa: BLE001
            shut_errors.append(exc)

    t_init = Thread(target=_run_init)
    t_shut = Thread(target=_run_shutdown)
    t_reinit = Thread(target=lambda: _capture_reinit())

    def _capture_reinit() -> None:
        try:
            coord.startup()
        except BaseException as exc:  # noqa: BLE001
            reinit_errors.append(exc)

    t_init.start()
    try:
        assert h["driver_init_entered"].wait(timeout=5.0)
        t_shut.start()
        assert coord.wait_for_state("CLOSING", timeout=5.0)
        h["driver_init_release"].set()

        # Wait until init enters drv.close() on the locally created driver
        assert close_started.wait(timeout=5.0)
        # Positive-grace shutdown must STILL be waiting while drv.close() is blocked
        assert t_shut.is_alive()
        assert coord.state == "CLOSING"
        assert h["created_engines"][0].dispose_calls == 0

        # New startup must be refused while locally created resources are still disposing
        t_reinit.start()
        t_reinit.join(timeout=5.0)
        assert not t_reinit.is_alive()
        assert len(reinit_errors) == 1 and isinstance(reinit_errors[0], api_main.AppShutdownError)
    finally:
        h["driver_init_release"].set()
        close_gate.set()
        t_init.join(timeout=5.0)
        t_shut.join(timeout=5.0)

    assert not t_init.is_alive() and not t_shut.is_alive()
    assert len(init_errors) == 1 and isinstance(init_errors[0], api_main.AppShutdownError)
    assert not shut_errors
    assert coord.state == "CLOSED"
    assert h["created_drivers"][0].close_calls == 1
    assert h["created_engines"][0].dispose_calls == 1


def test_api_http_scope_path_root_path_and_mounted_subapp_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from starlette.applications import Starlette
    from starlette.routing import Mount

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="root_path_mount.db")
    api_main = h["api_main"]

    # 1. Direct unit checks for root_path segment-boundary stripping
    assert api_main._http_scope_path({"path": "/health", "root_path": ""}) == "/health"
    assert api_main._http_scope_path({"path": "/health", "root_path": "/"}) == "/health"
    assert api_main._http_scope_path({"path": "/api/health", "root_path": "/api"}) == "/health"
    assert api_main._http_scope_path({"path": "/api/health/ready", "root_path": "/api/"}) == "/health/ready"
    assert api_main._http_scope_path({"path": "/api", "root_path": "/api"}) == "/"
    assert api_main._http_scope_path({"path": "/health", "root_path": "/api"}) == "/health"
    assert api_main._http_scope_path({"path": "/v1health", "root_path": "/v1"}) == "/v1health"
    assert api_main._http_scope_path({"path": "/apihealth/ready", "root_path": "/api"}) == "/apihealth/ready"

    # 2. Mounted ASGI sub-application behavior
    child_app = api_main.create_app()
    parent_app = Starlette(routes=[Mount("/sub", app=child_app)])

    with TestClient(parent_app) as client:
        assert client.get("/sub/health").status_code == 200
        assert child_app.state.lifecycle.state == "UNINIT"
        assert client.get("/sub/health/ready").status_code == 200
        assert child_app.state.lifecycle.state == "READY"

    child_app.state.lifecycle.shutdown()
    assert child_app.state.lifecycle.state == "CLOSED"
    closed_client = TestClient(parent_app)
    assert closed_client.get("/sub/health").status_code == 200
    ready_closed = closed_client.get("/sub/health/ready")
    assert ready_closed.status_code == 503
    assert ready_closed.json() == {"status": "shutting_down", "ready": False}
    assert closed_client.post("/sub/source-docs/validate").status_code == 503

    # 3. Partial-prefix path (/v1health with root_path=/v1) must NOT bypass middleware as /health
    direct_app = api_main.create_app()
    direct_app.state.lifecycle.startup()
    direct_app.state.lifecycle.shutdown()
    assert direct_app.state.lifecycle.state == "CLOSED"

    sent_messages: list[dict[str, Any]] = []

    async def _receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def _send(msg: dict[str, Any]) -> None:
        sent_messages.append(msg)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/v1health",
        "root_path": "/v1",
        "headers": [],
    }
    asyncio.run(direct_app(scope, _receive, _send))
    start_msg = next(m for m in sent_messages if m["type"] == "http.response.start")
    assert start_msg["status"] == 503


def test_api_websocket_in_handler_app_shutdown_error_closes_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event, Thread

    import anyio
    from starlette.websockets import WebSocketDisconnect

    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ws_in_handler_shutdown.db")
    api_main = h["api_main"]
    app = api_main.create_app(shutdown_grace_seconds=0.0)
    ws_connected = Event()
    proceed_to_get_deps = Event()

    @app.websocket("/_test/ws_late_deps")
    async def _ws_late_deps(websocket: WebSocket) -> None:
        await websocket.accept()
        ws_connected.set()
        assert await anyio.to_thread.run_sync(proceed_to_get_deps.wait, 5.0)
        _ = app.state.get_deps()  # raises AppShutdownError inside WebSocket handler

    coord = app.state.lifecycle
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/_test/ws_late_deps") as ws:
                assert ws_connected.wait(timeout=5.0)
                t_shut = Thread(target=lambda: _ignore_timeout(coord.shutdown))

                def _ignore_timeout(fn: Any) -> None:
                    try:
                        fn()
                    except api_main.AppShutdownTimeoutError:
                        pass

                t_shut.start()
                assert coord.wait_for_state("CLOSING", timeout=5.0)
                proceed_to_get_deps.set()
                t_shut.join(timeout=5.0)
                ws.receive_text()
        assert exc_info.value.code == 1013
        assert coord.wait_for_state("CLOSED", timeout=5.0)

    assert h["created_engines"][0].dispose_calls == 1
    assert h["created_drivers"][0].close_calls == 1


def test_api_create_app_rejects_contradictory_ownership_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = _setup_lifecycle_harness(tmp_path, monkeypatch, db_name="ownership_validation.db")
    api_main = h["api_main"]
    eng = h["new_engine"]()
    drv = h["new_driver"]()
    try:
        with pytest.raises(ValueError, match="owns_db_engine"):
            api_main.create_app(owns_db_engine=False)
        with pytest.raises(ValueError, match="owns_neo4j_driver"):
            api_main.create_app(owns_neo4j_driver=False)

        # Valid combinations succeed
        a1 = api_main.create_app(db_engine=eng, owns_db_engine=False)
        a2 = api_main.create_app(db_engine=eng, owns_db_engine=True)
        a3 = api_main.create_app(neo4j_driver=drv, owns_neo4j_driver=False)
        a4 = api_main.create_app(neo4j_driver=drv, owns_neo4j_driver=True)
        a5 = api_main.create_app(owns_db_engine=True, owns_neo4j_driver=True)
        assert all(x is not None for x in (a1, a2, a3, a4, a5))
    finally:
        eng._inner.dispose()


def test_api_injected_deps_do_not_require_env_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.config as cfg

    for var in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE", "DATABASE_URL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(cfg, "REPO_ROOT", tmp_path)

    engine = create_db_engine(f"sqlite:///{tmp_path / 'no_env.db'}")
    try:
        init_schema(engine)
        manifest, _ = frozen()
        docs = baseline()
        model = project(docs, manifest)
        drv = _FakeNeo4jDriver(
            f"{manifest.manifest_id}/0.1.0",
            graph_checksum(model.nodes, model.rels),
            model,
        )
        app = create_app(db_engine=engine, neo4j_driver=drv, data_root=DATA_ROOT)  # type: ignore[arg-type]
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            ready = client.get("/health/ready")
            assert ready.status_code == 200
            assert ready.json()["status"] == "ready"
            assert client.post("/source-docs/validate").status_code == 200
            assert app.state.lifecycle.get_deps().neo4j_database == "neo4j"
    finally:
        engine.dispose()
