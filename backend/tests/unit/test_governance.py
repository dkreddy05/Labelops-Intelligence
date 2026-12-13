"""Unit tests for REF actor authorization and W-05 implementation enforcement (Batch 3)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from app.governance import (
    CCB_DECISION_ROLES,
    ECO_TRANSITION_ROLES,
    FINDING_DECISION_ROLES,
    LINK_REVIEW_ROLES,
    MANIFEST_FREEZE_ROLES,
    ActorAuthorizationError,
    GovernanceConflictError,
    load_pinned_ref_model,
    resolve_pinned_link_status,
    verify_ref_actor,
    verify_w05_implementation,
)
from app.source_docs.manifest import freeze, write_manifest
from app.source_docs.models import ReferenceData
from app.source_docs.reader import parse_document, read_document_set
from tests.support import DATA_ROOT, copy_data_root, frozen, ps_c_payload


def _pinned_ref() -> ReferenceData:
    manifest, _ = frozen()
    return load_pinned_ref_model(manifest, DATA_ROOT)


# --- Scope 1: REF actor identity, role membership, whitespace & RBAC ---------


@pytest.mark.parametrize(
    ("actor_id", "actor_role", "allowed"),
    [
        ("USR-SYN-07", "MANUFACTURING_ENGINEER", ECO_TRANSITION_ROLES["PROPOSED"]),
        ("USR-SYN-03", "LABELING_LEAD", ECO_TRANSITION_ROLES["UNDER_IMPACT_ASSESSMENT"]),
        ("USR-SYN-08", "CCB_CHAIR", CCB_DECISION_ROLES),
        ("USR-SYN-01", "CCB_MEMBER", CCB_DECISION_ROLES),
        ("USR-SYN-06", "REGULATORY_AFFAIRS_SPECIALIST", LINK_REVIEW_ROLES),
        ("USR-SYN-05", "LABELING_SPECIALIST", LINK_REVIEW_ROLES),
        ("USR-SYN-03", "LABELING_LEAD", FINDING_DECISION_ROLES),
        ("USR-SYN-03", None, MANIFEST_FREEZE_ROLES),
    ],
)
def test_verify_ref_actor_accepts_valid_human_assignments(
    actor_id: str, actor_role: str | None, allowed: frozenset[str]
) -> None:
    ref_model = _pinned_ref()
    uid, role = verify_ref_actor(ref_model, actor_id=actor_id, actor_role=actor_role, allowed_roles=allowed)
    assert uid == actor_id
    assert role in allowed


@pytest.mark.parametrize(
    ("actor_id", "actor_role", "allowed"),
    [
        ("AI", "LABELING_SPECIALIST", LINK_REVIEW_ROLES),
        ("SYSTEM", "LABELING_LEAD", MANIFEST_FREEZE_ROLES),
        ("IMPACT_ENGINE", "CCB_CHAIR", CCB_DECISION_ROLES),
        (" AI ", "LABELING_SPECIALIST", LINK_REVIEW_ROLES),
        (" USR-SYN-07", "MANUFACTURING_ENGINEER", ECO_TRANSITION_ROLES["PROPOSED"]),
        ("USR-SYN-07", " MANUFACTURING_ENGINEER ", ECO_TRANSITION_ROLES["PROPOSED"]),
        ("   ", "MANUFACTURING_ENGINEER", ECO_TRANSITION_ROLES["PROPOSED"]),
        ("USR-SYN-99", "LABELING_SPECIALIST", LINK_REVIEW_ROLES),
        ("USR-SYN-01", "UNKNOWN_ROLE", LINK_REVIEW_ROLES),
        ("USR-SYN-01", "MANUFACTURING_ENGINEER", ECO_TRANSITION_ROLES["PROPOSED"]),  # wrong role for user
        ("USR-SYN-02", "CCB_CHAIR", CCB_DECISION_ROLES),  # USR-SYN-02 is CCB_MEMBER, not CCB_CHAIR
        ("USR-SYN-07", "MANUFACTURING_ENGINEER", CCB_DECISION_ROLES),  # role not permitted for CCB
        ("USR-SYN-05", "LABELING_SPECIALIST", ECO_TRANSITION_ROLES["APPROVED"]),
        ("USR-SYN-05", None, MANIFEST_FREEZE_ROLES),  # specialist lacks freeze permission
    ],
)
def test_verify_ref_actor_rejects_unauthorized_or_malformed_actors(
    actor_id: str, actor_role: str | None, allowed: frozenset[str]
) -> None:
    ref_model = _pinned_ref()
    with pytest.raises(ActorAuthorizationError):
        verify_ref_actor(ref_model, actor_id=actor_id, actor_role=actor_role, allowed_roles=allowed)


def test_load_pinned_ref_model_ignores_newer_ref_files_on_disk(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    manifest, _ = frozen()

    # Add a newer REF-LABELOPS@B.yaml granting USR-SYN-99 on disk; pinned manifest still pins @A
    ref_a = yaml.safe_load((data_root / "source-docs" / "REF-LABELOPS@A.yaml").read_text(encoding="utf-8"))
    ref_a["revision"] = "B"
    ref_a["supersedes"] = "REF-LABELOPS@A"
    ref_a["users"].append({"user_id": "USR-SYN-99", "display_name": "Rogue", "roles": ["CCB_CHAIR"], "synthetic": True})
    (data_root / "source-docs" / "REF-LABELOPS@B.yaml").write_text(yaml.safe_dump(ref_a), encoding="utf-8")

    pinned_ref = load_pinned_ref_model(manifest, data_root)
    assert pinned_ref.revision == "A"
    with pytest.raises(ActorAuthorizationError):
        verify_ref_actor(pinned_ref, actor_id="USR-SYN-99", actor_role="CCB_CHAIR", allowed_roles=CCB_DECISION_ROLES)


# --- Scope 2: W-05 implementation enforcement ------------------------------


def test_w05_accepts_valid_released_implementing_ps(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    manifest, _ = frozen()
    write_manifest(manifest, data_root / "manifests")

    ps_c = data_root / "source-docs" / "PS-CF3018@C.yaml"
    ps_c.write_text(yaml.safe_dump(ps_c_payload(), sort_keys=False), encoding="utf-8")
    parsed, problems = parse_document(ps_c)
    assert parsed is not None and not problems

    verified_ref = verify_w05_implementation(
        eco_ref="ECO-1042@A",
        manifest=manifest,
        data_root=data_root,
        implemented_ps_ref="PS-CF3018@C",
    )
    assert verified_ref == "PS-CF3018@C"


def test_w05_rejects_missing_or_non_released_ps(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    manifest, _ = frozen()

    with pytest.raises(GovernanceConflictError):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )

    ps_c = data_root / "source-docs" / "PS-CF3018@C.yaml"
    ps_c.write_text(yaml.safe_dump(ps_c_payload(status="IN_REVIEW"), sort_keys=False), encoding="utf-8")
    with pytest.raises(GovernanceConflictError, match="RELEASED"):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )


def test_w05_rejects_wrong_doc_id_product_ref_or_baseline_revision(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    manifest, _ = frozen()

    # Baseline revision itself cannot satisfy W-05
    with pytest.raises(GovernanceConflictError):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@B",
        )

    # Wrong doc_id / product_ref
    wrong_ps = data_root / "source-docs" / "PS-XX9999@C.yaml"
    wrong_ps.write_text(
        yaml.safe_dump(ps_c_payload(doc_id="PS-XX9999", product_ref="XX-9999"), sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(GovernanceConflictError):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-XX9999@C",
        )


def test_w05_rejects_bad_change_history_or_missing_new_value(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    manifest, _ = frozen()
    ps_c = data_root / "source-docs" / "PS-CF3018@C.yaml"

    # 1. Missing eco_ref in change_history
    ps_c.write_text(yaml.safe_dump(ps_c_payload(history_eco_ref=None), sort_keys=False), encoding="utf-8")
    with pytest.raises(GovernanceConflictError, match="change_history"):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )

    # 2. Wrong history revision (attached to @B instead of @C)
    ps_c.write_text(yaml.safe_dump(ps_c_payload(history_rev="B"), sort_keys=False), encoding="utf-8")
    with pytest.raises(GovernanceConflictError, match="change_history"):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )

    # 3. Unrelated variant has RADIATION, unrelated parameter has RADIATION, but target variant still has EO
    ps_c.write_text(
        yaml.safe_dump(
            ps_c_payload(steril_value="EO", extra_variant=True, other_param_value="RADIATION"),
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    with pytest.raises(GovernanceConflictError):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )


def test_w05_multi_variant_scope_requires_every_resolved_variant(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    # Upgrade baseline PS-CF3018@B to have two ACTIVE variants before freezing a test manifest
    ps_b_path = data_root / "source-docs" / "PS-CF3018@B.yaml"
    ps_b = yaml.safe_load(ps_b_path.read_text(encoding="utf-8"))
    ps_b["variants"].append(
        {"variant_id": "VAR-CF3018-4.0x20", "diameter_mm": 4.0, "length_mm": 20, "status": "ACTIVE"}
    )
    for param in ps_b["parameters"]:
        v0 = dict(param["values"][0])
        v0["value_id"] = "VAL-02"
        v0["variant"] = "VAR-CF3018-4.0x20"
        param["values"].append(v0)
    ps_b_path.write_text(yaml.safe_dump(ps_b, sort_keys=False), encoding="utf-8")

    docs, problems = read_document_set(sorted((data_root / "source-docs").glob("*.yaml")))
    assert docs is not None and not problems
    manifest, _ = freeze(docs, data_root, "USR-SYN-03")

    # Create PS-CF3018@C where VAR-CF3018-3.0x18 is RADIATION but VAR-CF3018-4.0x20 is still EO -> MUST reject
    ps_c_partial = dict(ps_b)
    ps_c_partial["revision"] = "C"
    ps_c_partial["supersedes"] = "PS-CF3018@B"
    ps_c_partial["change_history"] = [
        *ps_b["change_history"],
        {"revision": "C", "date": "2026-12-01", "summary": "Partial impl", "eco_ref": "ECO-1042@A"},
    ]
    for param in ps_c_partial["parameters"]:
        if param["param_id"] == "PARAM-STERIL-METHOD":
            param["values"] = [
                {"value_id": "VAL-01", "variant": "VAR-CF3018-3.0x18", "value": "RADIATION"},
                {"value_id": "VAL-02", "variant": "VAR-CF3018-4.0x20", "value": "EO"},
            ]
    ps_c_path = data_root / "source-docs" / "PS-CF3018@C.yaml"
    ps_c_path.write_text(yaml.safe_dump(ps_c_partial, sort_keys=False), encoding="utf-8")

    with pytest.raises(GovernanceConflictError, match="VAR-CF3018-4.0x20"):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )

    # Update BOTH resolved variants to RADIATION -> passes!
    for param in ps_c_partial["parameters"]:
        if param["param_id"] == "PARAM-STERIL-METHOD":
            param["values"][1]["value"] = "RADIATION"
    ps_c_path.write_text(yaml.safe_dump(ps_c_partial, sort_keys=False), encoding="utf-8")
    assert (
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )
        == "PS-CF3018@C"
    )

    # Deactivating resolved variant in PS-CF3018@C must be rejected
    ps_c_partial["variants"][1]["status"] = "INACTIVE"
    ps_c_path.write_text(yaml.safe_dump(ps_c_partial, sort_keys=False), encoding="utf-8")
    with pytest.raises(GovernanceConflictError, match="ACTIVE"):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )


def test_w05_auto_discovery_and_internal_doc_ref_mismatch(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    manifest, _ = frozen()

    # Auto-discovery with no candidates fails
    with pytest.raises(GovernanceConflictError, match="W-05 requires"):
        verify_w05_implementation(eco_ref="ECO-1042@A", manifest=manifest, data_root=data_root)

    # Stale DRAFT PS@D alongside valid RELEASED PS@C: auto-discovery selects RELEASED PS@C cleanly
    ps_c = data_root / "source-docs" / "PS-CF3018@C.yaml"
    ps_d_draft = data_root / "source-docs" / "PS-CF3018@D.yaml"
    ps_c.write_text(yaml.safe_dump(ps_c_payload(), sort_keys=False), encoding="utf-8")
    ps_d_draft.write_text(
        yaml.safe_dump(ps_c_payload(revision="D", status="DRAFT", history_rev="D"), sort_keys=False),
        encoding="utf-8",
    )
    assert verify_w05_implementation(eco_ref="ECO-1042@A", manifest=manifest, data_root=data_root) == "PS-CF3018@C"

    # Filename PS-CF3018@C.yaml claiming internal revision D fails explicit ref check
    ps_c.write_text(
        yaml.safe_dump(ps_c_payload(revision="D", history_rev="D"), sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(GovernanceConflictError, match="declares doc_ref"):
        verify_w05_implementation(
            eco_ref="ECO-1042@A",
            manifest=manifest,
            data_root=data_root,
            implemented_ps_ref="PS-CF3018@C",
        )


# --- Scope 3: Link Review Integrity (manifest-pinned EvidenceRef & status) ---


def test_resolve_pinned_link_status_validates_evidenceref_doc_and_link() -> None:
    manifest, _ = frozen()
    assert (
        resolve_pinned_link_status(
            manifest=manifest,
            data_root=DATA_ROOT,
            evidence_ref="LCS-CF3018@B#LE-014/DF-02",
            doc_ref="LCS-CF3018@B",
        )
        == "UNVERIFIED"
    )
    assert (
        resolve_pinned_link_status(
            manifest=manifest,
            data_root=DATA_ROOT,
            evidence_ref="RTM-CF3018@A#ROW-011",
            doc_ref="RTM-CF3018@A",
        )
        == "VERIFIED"
    )

    # Doc-only ref (no locator), invalid syntax, doc_ref mismatch, unpinned doc revision, unknown link
    for bad_ev, bad_doc in (
        ("LCS-CF3018@B", "LCS-CF3018@B"),
        ("not-an-evidence-ref", "LCS-CF3018@B"),
        ("LCS-CF3018@B#LE-014/DF-02", "RTM-CF3018@A"),
        ("LCS-CF3018@C#LE-014/DF-02", "LCS-CF3018@C"),
        ("PS-CF3018@B#PARAM-STERIL-METHOD", "PS-CF3018@B"),
        ("LCS-CF3018@B#LE-014/DF-99", "LCS-CF3018@B"),
        ("LCS-CF3018@B#LE-010", "LCS-CF3018@B"),
        ("RTM-CF3018@A#ROW-999", "RTM-CF3018@A"),
    ):
        with pytest.raises((ValueError, LookupError)):
            resolve_pinned_link_status(
                manifest=manifest,
                data_root=DATA_ROOT,
                evidence_ref=bad_ev,
                doc_ref=bad_doc,
            )
