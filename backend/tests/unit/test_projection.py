"""Projection of the baseline document set into graph form (design §4–5, ADR-0004).

Tests 1–7 check, without a database, the same facts the Neo4j integration
tests check after loading.
"""

from collections import Counter

import pytest

from app.graph_loader.checksum import graph_checksum
from app.graph_loader.projection import NODE_LABELS, REL_TYPES, GraphModel, RelSpec, project
from app.source_docs.ids import EvidenceRef
from tests.support import baseline, frozen

EXPECTED_NODES = {
    "DocumentRevision": 6, "Product": 1, "ProductVariant": 1, "Parameter": 5, "ECO": 1, "ChangeLine": 1,
    "LabelElement": 6, "Symbol": 2, "RegulatorySource": 1, "Requirement": 4, "Market": 2, "Language": 3,
    "Packaging": 2, "Label": 6, "LabelRevision": 7, "LabelConfiguration": 9,
}


@pytest.fixture(scope="module")
def model() -> GraphModel:
    manifest, _ = frozen()
    return project(baseline(), manifest)


def rels(model: GraphModel, rel_type: str) -> list[RelSpec]:
    return [r for r in model.rels if r.type == rel_type]


def test_node_counts(model: GraphModel) -> None:
    assert dict(model.node_counts()) == EXPECTED_NODES
    assert len(model.nodes) == 57


def test_relationship_total(model: GraphModel) -> None:
    assert len(model.rels) == 131  # 128 from the design + 3 TRACES_LANGUAGE
    assert model.rel_counts()["TRACES_LANGUAGE"] == 3
    assert "INCLUDES" not in model.rel_counts()  # added by the loader, not the projection


def test_1_product_variant_parameter_chain(model: GraphModel) -> None:
    assert [(r.from_key, r.to_key) for r in rels(model, "HAS_VARIANT")] == [("CF3018", "CF3018:VAR-CF3018-3.0x18")]
    params = sorted(r.to_key for r in rels(model, "HAS_PARAMETER"))
    assert "CF3018:PARAM-STERIL-METHOD" in params and len(params) == 5
    # The value is per variant, so it lives on HAS_PARAMETER (design §4).
    steril = next(r for r in rels(model, "HAS_PARAMETER") if r.to_key == "CF3018:PARAM-STERIL-METHOD")
    assert steril.props["value"] == "EO"


def test_2_eco_proposes_change_to_sterilization_method(model: GraphModel) -> None:
    (prop,) = rels(model, "PROPOSES_CHANGE_TO")
    assert (prop.from_key, prop.to_key) == ("ECO-1042/CHG-01", "CF3018:PARAM-STERIL-METHOD")
    assert (prop.props["old_value"], prop.props["new_value"]) == ("EO", "RADIATION")
    assert prop.props["resolved_variant_keys"] == ["CF3018:VAR-CF3018-3.0x18"]


def test_3_label_elements_derived_from_sterilization(model: GraphModel) -> None:
    derived = {r.props["link_key"]: r.props["verif_status_at_release"]
               for r in rels(model, "DERIVED_FROM") if r.to_key == "CF3018:PARAM-STERIL-METHOD"}
    assert derived == {
        "CF3018:LE-010/DF-01": "VERIFIED",
        "CF3018:LE-011/DF-01": "VERIFIED",
        "CF3018:LE-014/DF-02": "UNVERIFIED",
        "CF3018:LE-015/DF-02": "REJECTED",  # kept in the graph with its status; excluded from traversal
    }


def test_4_requirements_satisfied_by_elements_per_market(model: GraphModel) -> None:
    sat = rels(model, "SATISFIED_BY")
    assert len(sat) == 12
    assert {r.props["market"] for r in sat} == {"REF:MKT-EU", "REF:MKT-US"}
    row011 = next(r for r in sat if r.props["row_key"] == "CF3018:ROW-011")
    assert (row011.from_key, row011.to_key, row011.props["market"]) == (
        "CF3018:REQ-SYN-004", "CF3018:LE-014", "REF:MKT-EU")


def test_5_revisions_contain_elements_and_supersede(model: GraphModel) -> None:
    contains = {(r.from_key, r.to_key) for r in rels(model, "CONTAINS")}
    assert ("CF3018:LBL-CARTON-001/REV-C", "CF3018:LE-010") in contains
    assert [(r.from_key, r.to_key) for r in rels(model, "SUPERSEDES")] == [
        ("CF3018:LBL-CARTON-001/REV-C", "CF3018:LBL-CARTON-001/REV-B")]
    old = next(n for n in model.nodes if n.key == "CF3018:LBL-CARTON-001/REV-B")
    assert old.props["status"] == "SUPERSEDED"


def test_6_configurations_are_fully_linked(model: GraphModel) -> None:
    configs = [n.key for n in model.nodes if n.label == "LabelConfiguration"]
    for rel_type in ("CONFIGURES", "FOR_MARKET", "IN_LANGUAGE", "USES_PACKAGING", "USES_REVISION"):
        assert sorted(r.from_key for r in rels(model, rel_type)) == sorted(configs), rel_type
    cfg008 = {r.type: r.to_key for r in model.rels if r.from_key == "CF3018:CFG-008"}
    assert (cfg008["FOR_MARKET"], cfg008["IN_LANGUAGE"]) == ("REF:MKT-EU", "REF:LANG-fr")


def test_7_every_node_and_relationship_carries_evidence(model: GraphModel) -> None:
    doc_refs = {n.key for n in model.nodes if n.label == "DocumentRevision"}
    for node in model.nodes:
        assert node.props["synthetic"] is True
        assert EvidenceRef.parse(node.props["evidence_ref"]).doc_ref in doc_refs, node.key
    for rel in model.rels:
        assert EvidenceRef.parse(rel.props["evidence_ref"]).doc_ref in doc_refs, rel.link_uid
        assert rel.props["link_class"] in {"STRUCTURAL", "JUDGEMENT", "PROPOSAL"}
        assert rel.link_uid == f"{rel.props['evidence_ref']}|{rel.type}|{rel.to_key}"


def test_keys_and_link_uids_are_unique(model: GraphModel) -> None:
    assert len({n.key for n in model.nodes}) == len(model.nodes)
    assert len({r.link_uid for r in model.rels}) == len(model.rels)


def test_types_come_from_the_allow_lists(model: GraphModel) -> None:
    assert {n.label for n in model.nodes} <= set(NODE_LABELS)
    for r in model.rels:
        assert (r.from_label, r.to_label) == REL_TYPES[r.type]


def test_properties_are_neo4j_primitives(model: GraphModel) -> None:
    allowed = (str, int, float, bool)
    for item in [*model.nodes, *model.rels]:
        for name, value in item.props.items():
            ok = isinstance(value, allowed) or (isinstance(value, list) and all(isinstance(v, allowed) for v in value))
            assert ok, f"{name}={value!r}"


def test_projection_and_checksum_are_deterministic(model: GraphModel) -> None:
    manifest, _ = frozen()
    again = project(baseline(), manifest)
    assert again == model
    assert graph_checksum(again.nodes, again.rels) == graph_checksum(model.nodes, model.rels)


def test_checksum_ignores_build_id_but_not_content(model: GraphModel) -> None:
    base = graph_checksum(model.nodes, model.rels)
    tagged = [type(n)(n.label, n.key, {**n.props, "build_id": "X/1"}) for n in model.nodes]
    assert graph_checksum(tagged, model.rels) == base
    first = model.nodes[0]
    changed = [type(first)(first.label, first.key, {**first.props, "title": "edited"}), *model.nodes[1:]]
    assert graph_checksum(changed, model.rels) != base


def test_rel_counts_match_design_table(model: GraphModel) -> None:
    counts: Counter[str] = model.rel_counts()
    assert counts["DERIVED_FROM"] == len([r for r in model.rels if r.type == "DERIVED_FROM"])
    assert sum(counts.values()) == 131
