"""Validator behaviour on the clean baseline and on the ECO negative cases (02 §8)."""

from collections.abc import Callable
from pathlib import Path

import pytest

from app.source_docs.validation.rules import validate_document_set
from tests.support import baseline, overlay_with, report_for


def test_baseline_has_no_errors_and_exactly_the_planned_gap() -> None:
    report = validate_document_set(baseline())
    assert report.errors == ()
    assert report.gap_ids == ("GAP:V-13:LCM-CF3018@A#CFG-008",)
    assert report.gaps[0].subject_keys == ("CF3018:CFG-008",)


def test_baseline_translation_notes_are_info_only() -> None:
    report = validate_document_set(baseline())
    assert [(f.rule, f.subject) for f in report.infos] == [
        ("LCM-08", "LCM-CF3018@A#CFG-002"),
        ("LCM-08", "LCM-CF3018@A#CFG-007"),
        ("LCM-08", "LCM-CF3018@A#CFG-008"),
    ]


def test_validation_is_deterministic() -> None:
    assert validate_document_set(baseline()) == validate_document_set(baseline())


ECO = "ECO-1042@A.yaml"

NEGATIVE_ECO_CASES: list[tuple[str, Callable[[str], str], str]] = [
    ("old value differs from baseline", lambda t: t.replace("old_value: EO", "old_value: RADIATION"), "V-06"),
    ("new value not allowed", lambda t: t.replace("new_value: RADIATION", "new_value: STEAM"), "ECO-06"),
    ("no actual change", lambda t: t.replace("new_value: RADIATION", "new_value: EO"), "ECO-06"),
    ("baseline not the PS in the set", lambda t: t.replace("  product_spec: PS-CF3018@B", "  product_spec: PS-CF3018@A"), "V-16"),
    ("ALL_ACTIVE with a variants list",
     lambda t: t.replace("variant_scope: ALL_ACTIVE", "variant_scope: ALL_ACTIVE\n    variants: [VAR-CF3018-3.0x18]"), "ECO-04"),
    ("declared impact to unknown element", lambda t: t.replace("element_ref: LCS-CF3018@B#LE-010", "element_ref: LCS-CF3018@B#LE-099"), "V-03"),
    ("request not frozen", lambda t: t.replace("status: RELEASED", "status: IN_REVIEW", 1), "V-04"),
]


@pytest.mark.parametrize(("case", "transform", "rule"), NEGATIVE_ECO_CASES, ids=[c[0] for c in NEGATIVE_ECO_CASES])
def test_eco_negative_cases_are_errors(tmp_path: Path, case: str, transform: Callable[[str], str], rule: str) -> None:
    report = report_for(overlay_with(tmp_path, ECO, transform))
    assert rule in {f.rule for f in report.errors}, f"{case}: {[f.to_dict() for f in report.errors]}"


def test_rejected_link_does_not_count_as_coverage(tmp_path: Path) -> None:
    # Rejecting LE-013's only link leaves PARAM-SHELF-LIFE uncovered (V-15, README §5.4).
    def reject(text: str) -> str:
        start = text.index("parameter: PS-CF3018@B#PARAM-SHELF-LIFE")
        block = text[start:]
        block = block.replace(
            "          status: VERIFIED\n          origin: HUMAN\n",
            "          status: REJECTED\n          origin: HUMAN\n          rationale: \"synthetic test rejection\"\n", 1)
        return text[:start] + block

    report = report_for(overlay_with(tmp_path, "LCS-CF3018@B.yaml", reject))
    assert "GAP:V-15:PS-CF3018@B#PARAM-SHELF-LIFE" in report.gap_ids


def test_reviewer_must_hold_the_stated_role(tmp_path: Path) -> None:
    report = report_for(overlay_with(tmp_path, "RTM-CF3018@A.yaml", lambda t: t.replace("reviewer_id: USR-SYN-06", "reviewer_id: USR-SYN-05", 1)))
    assert any(f.rule == "V-08" and "does not hold role" in f.message for f in report.errors)


def test_unknown_reference_data_id_is_v17(tmp_path: Path) -> None:
    report = report_for(overlay_with(tmp_path, "LCM-CF3018@A.yaml", lambda t: t.replace("language: LANG-fr", "language: LANG-it", 1)))
    assert any(f.rule == "V-17" and "LANG-it" in f.message for f in report.errors)
