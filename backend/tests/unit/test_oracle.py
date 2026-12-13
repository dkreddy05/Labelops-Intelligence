"""Cross-check the ECO-1042 oracle against the projected graph, without Neo4j.

This walks the projection in plain Python. It does not test the Cypher in
``app.graph_query.candidates`` (that is integration test 10); it makes sure the
oracle that test 10 compares against is itself consistent with the documents.
"""

import json

from app.graph_loader.projection import GraphModel, project
from tests.support import ORACLE, baseline, frozen


def walk(model: GraphModel) -> dict[str, dict]:
    nodes = {n.key: n for n in model.nodes}
    out: dict[str, list] = {}
    for r in model.rels:
        out.setdefault(r.type, []).append(r)

    def targets(rel_type: str, src: str) -> list[str]:
        return [r.to_key for r in out.get(rel_type, []) if r.from_key == src]

    (prop,) = out["PROPOSES_CHANGE_TO"]
    variants = set(prop.props["resolved_variant_keys"])
    current = {r.to_key for r in out["HAS_REVISION"]
               if nodes[r.from_key].props["status"] == "ACTIVE" and nodes[r.to_key].props["status"] == "CURRENT"}
    result = {}
    for link in out["DERIVED_FROM"]:
        if link.to_key != prop.to_key or link.props["verif_status_at_release"] == "REJECTED":
            continue
        el = link.from_key
        revs = sorted(r.from_key for r in out["CONTAINS"] if r.to_key == el and r.from_key in current)
        cfgs = sorted(c.from_key for c in out["USES_REVISION"]
                      if c.to_key in revs and nodes[c.from_key].props["status"] == "ACTIVE"
                      and set(targets("CONFIGURES", c.from_key)) & variants)
        result[link.props["link_key"]] = {
            "label_revisions": revs,
            "configurations": cfgs,
            "markets": sorted({m for c in cfgs for m in targets("FOR_MARKET", c)}),
            "languages": sorted({x for c in cfgs for x in targets("IN_LANGUAGE", c)}),
            "packaging": sorted({x for c in cfgs for x in targets("USES_PACKAGING", c)}),
            "trace_rows": sorted(s.props["row_key"] for s in out["SATISFIED_BY"] if s.to_key == el),
        }
    return result


def test_oracle_matches_the_projected_graph() -> None:
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    manifest, _ = frozen()
    walked = walk(project(baseline(), manifest))
    assert set(walked) == set(oracle["candidates"])
    for link_key, exp in oracle["candidates"].items():
        for field, value in walked[link_key].items():
            assert value == exp[field], f"{link_key}.{field}"


def test_oracle_is_marked_synthetic_and_not_a_decision() -> None:
    notice = json.loads(ORACLE.read_text(encoding="utf-8"))["_notice"]
    assert notice.startswith("SYNTHETIC — NOT REAL DATA")
    assert "not impact classifications" in notice
