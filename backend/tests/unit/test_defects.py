"""Intentional-defect fixtures DEF-01..04: each must produce exactly its expected findings.

The expected results live next to each fixture in ``defect.yaml``, so the test
and the fixture cannot drift apart.
"""

from collections import Counter

import pytest

from app.graph_loader.projection import project
from app.source_docs.manifest import ManifestFreezeError
from tests.support import DEFECTS, defect_ids, defect_spec, frozen, report_for


def test_all_four_defects_exist() -> None:
    assert defect_ids() == ["DEF-01", "DEF-02", "DEF-03", "DEF-04"]


def test_every_fixture_file_is_marked_as_an_intentional_defect() -> None:
    for path in DEFECTS.rglob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        assert "INTENTIONAL DEFECT" in "\n".join(text.splitlines()[:3]), path
        assert "SYNTHETIC — NOT REAL DATA" in text, path


@pytest.mark.parametrize("defect_id", defect_ids())
def test_defect_produces_expected_findings(defect_id: str) -> None:
    expected = defect_spec(defect_id)["expected"]
    report = report_for(DEFECTS / defect_id)

    actual_errors = [(f.rule, f.subject) for f in report.errors]
    assert actual_errors == [(e["rule"], e["subject"]) for e in expected["errors"]]
    for exp, finding in zip(expected["errors"], report.errors, strict=True):
        if "message_contains" in exp:
            assert exp["message_contains"] in finding.message
    if "gaps" in expected:
        assert list(report.gap_ids) == expected["gaps"]


@pytest.mark.parametrize("defect_id", defect_ids())
def test_freeze_matches_loadability(defect_id: str) -> None:
    expected = defect_spec(defect_id)["expected"]
    if expected["loadable"]:
        manifest, _ = frozen(DEFECTS / defect_id)
        assert manifest.manifest_id.startswith("MAN-")
    elif defect_id == "DEF-04":
        # The document does not parse, so there is no document set to freeze.
        from tests.support import read_set

        docs, findings = read_set(DEFECTS / defect_id)
        assert docs is None and findings
    else:
        with pytest.raises(ManifestFreezeError):
            frozen(DEFECTS / defect_id)


def test_def01_missing_trace_row_is_absent_from_the_projection() -> None:
    manifest, _ = frozen(DEFECTS / "DEF-01")
    from tests.support import read_set

    docs, _ = read_set(DEFECTS / "DEF-01")
    assert docs is not None
    model = project(docs, manifest)
    rels = Counter(r.type for r in model.rels)
    assert rels["SATISFIED_BY"] == defect_spec("DEF-01")["expected"]["satisfied_by_count"]
    assert not any(r.props.get("row_key") == "CF3018:ROW-011" for r in model.rels)
