"""Identifiers, global keys and evidence references (README §4–5, ADR-0003, ADR-0004 §5)."""

import pytest
from pydantic import TypeAdapter, ValidationError

from app.source_docs import ids


def test_product_token_removes_hyphen() -> None:
    assert ids.product_token("CF-3018") == "CF3018"


@pytest.mark.parametrize("bad", ["CF3018", "cf-3018", "CF-301", ""])
def test_product_token_rejects_invalid_reference(bad: str) -> None:
    with pytest.raises(ValueError):
        ids.product_token(bad)


def test_scoped_keys() -> None:
    assert ids.scoped_key("CF3018", "LE-014/DF-02") == "CF3018:LE-014/DF-02"
    assert ids.ref_key("MKT-EU") == "REF:MKT-EU"
    assert ids.eco_key("ECO-1042") == "ECO-1042"
    assert ids.change_line_key("ECO-1042", "CHG-01") == "ECO-1042/CHG-01"


@pytest.mark.parametrize("bad", ["LE@014", "LE#014", "LE:014", "LE|014"])
def test_reserved_characters_rejected_in_keys(bad: str) -> None:
    with pytest.raises(ValueError):
        ids.scoped_key("CF3018", bad)


def test_evidence_ref_parsing() -> None:
    item = ids.EvidenceRef.parse("LCS-CF3018@B#LE-014/DF-02")
    assert (item.doc_id, item.revision, item.locator, item.doc_ref) == ("LCS-CF3018", "B", "LE-014/DF-02", "LCS-CF3018@B")
    assert str(item) == "LCS-CF3018@B#LE-014/DF-02"
    doc = ids.EvidenceRef.parse("PS-CF3018@B")
    assert doc.locator is None and str(doc) == "PS-CF3018@B"
    assert ids.EvidenceRef.parse("PS-CF3018@B#VAR-CF3018-3.0x18").locator == "VAR-CF3018-3.0x18"


@pytest.mark.parametrize("bad", ["PS-CF3018", "PS-CF3018@b", "XX-CF3018@B#LE-014", "PS-CF3018@B#", "PS-CF3018@BB"])
def test_evidence_ref_rejects_malformed(bad: str) -> None:
    with pytest.raises(ValueError):
        ids.EvidenceRef.parse(bad)


def test_link_uid_is_evidence_type_target() -> None:
    assert ids.link_uid("LCM-CF3018@A#CFG-008", "IN_LANGUAGE", "REF:LANG-fr") == "LCM-CF3018@A#CFG-008|IN_LANGUAGE|REF:LANG-fr"


@pytest.mark.parametrize(
    ("alias", "good", "bad"),
    [
        (ids.VariantId, "VAR-CF3018-3.0x18", "VAR-CF3018-3x18"),
        (ids.LanguageId, "LANG-de-AT", "LANG-DE"),
        (ids.RequirementId, "REQ-SYN-001", "REQ-001"),
        (ids.SymbolId, "SYM-SYN-STERILE-R", "SYM-STERILE-R"),
        (ids.LabelId, "LBL-IFU-002", "LBL-BOX-002"),
        (ids.UserId, "USR-SYN-05", "USR-05"),
    ],
)
def test_id_patterns(alias: type, good: str, bad: str) -> None:
    adapter = TypeAdapter(alias)
    assert adapter.validate_python(good) == good
    with pytest.raises(ValidationError):
        adapter.validate_python(bad)
