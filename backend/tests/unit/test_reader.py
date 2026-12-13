"""YAML reading and single-document model checks."""

from pathlib import Path

from app.source_docs.reader import parse_document, read_document_set
from tests.support import SOURCE_DOCS, baseline, overlay_with, read_set


def test_baseline_parses_into_six_documents() -> None:
    docs = baseline()
    assert sorted(d.doc_ref for d in docs.documents) == [
        "ECO-1042@A", "LCM-CF3018@A", "LCS-CF3018@B", "PS-CF3018@B", "REF-LABELOPS@A", "RTM-CF3018@A",
    ]
    for doc in docs.documents:
        assert doc.model.synthetic is True
        assert doc.model.synthetic_notice == "SYNTHETIC — NOT REAL DATA"
        assert doc.model.status == "RELEASED"


def test_every_data_file_carries_the_synthetic_banner() -> None:
    for path in SOURCE_DOCS.glob("*.yaml"):
        assert path.read_text(encoding="utf-8").startswith("# SYNTHETIC — NOT REAL DATA."), path


def test_duplicate_yaml_key_is_rejected(tmp_path: Path) -> None:
    overlay = overlay_with(tmp_path, "PS-CF3018@B.yaml",
                           lambda t: t.replace("revision: B\n", "revision: B\nrevision: C\n", 1))
    _, findings = parse_document(overlay / "PS-CF3018@B.yaml")
    assert [f.rule for f in findings] == ["SCHEMA"]
    assert "duplicate key 'revision'" in findings[0].message


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    overlay = overlay_with(tmp_path, "PS-CF3018@B.yaml", lambda t: t.replace("product:\n", "colour: red\nproduct:\n", 1))
    _, findings = parse_document(overlay / "PS-CF3018@B.yaml")
    assert any(f.rule == "SCHEMA" and "colour" in f.message for f in findings)


def test_non_synthetic_document_is_rejected(tmp_path: Path) -> None:
    overlay = overlay_with(tmp_path, "REF-LABELOPS@A.yaml", lambda t: t.replace("synthetic: true\nsynthetic_notice", "synthetic: false\nsynthetic_notice", 1))
    _, findings = parse_document(overlay / "REF-LABELOPS@A.yaml")
    assert any("synthetic" in f.message for f in findings)


def test_verified_link_without_reviewer_is_v08(tmp_path: Path) -> None:
    overlay = overlay_with(tmp_path, "LCS-CF3018@B.yaml", lambda t: t.replace(
        "          reviewer_role: LABELING_SPECIALIST\n          reviewer_id: USR-SYN-05\n          reviewed_on: 2026-06-10\n", "", 1))
    _, findings = parse_document(overlay / "LCS-CF3018@B.yaml")
    assert [f.rule for f in findings] == ["V-08"]
    assert "label_elements/LE-010/derived_from/DF-01/verification" in findings[0].message


def test_unverified_link_with_reviewer_fields_is_v08(tmp_path: Path) -> None:
    overlay = overlay_with(tmp_path, "LCS-CF3018@B.yaml", lambda t: t.replace(
        "          status: UNVERIFIED\n", "          status: UNVERIFIED\n          reviewer_role: LABELING_SPECIALIST\n", 1))
    _, findings = parse_document(overlay / "LCS-CF3018@B.yaml")
    assert [f.rule for f in findings] == ["V-08"]


def test_boolean_value_map_keys_are_canonical() -> None:
    lcs = baseline().lcs_model
    le012 = next(e for e in lcs.label_elements if e.element_id == "LE-012")
    assert le012.derived_from[0].value_map == {"true": "For single use only.", "false": "OMIT"}


def test_missing_document_type_is_reported() -> None:
    paths = [p for p in sorted(SOURCE_DOCS.glob("*.yaml")) if not p.name.startswith("REF-")]
    docs, findings = read_document_set(paths)
    assert docs is None
    assert [(f.rule, f.subject) for f in findings] == [("V-01", "REFERENCE_DATA")]


def test_two_revisions_of_one_document_are_reported(tmp_path: Path) -> None:
    second = tmp_path / "PS-CF3018@C.yaml"
    second.write_text((SOURCE_DOCS / "PS-CF3018@B.yaml").read_text(encoding="utf-8").replace("revision: B\nstatus", "revision: C\nstatus", 1), encoding="utf-8")
    docs, findings = read_document_set(sorted(SOURCE_DOCS.glob("*.yaml")) + [second])
    assert docs is None
    assert any(f.rule == "V-18" for f in findings)


def test_read_set_without_overlay_has_no_findings() -> None:
    docs, findings = read_set()
    assert docs is not None and findings == []
